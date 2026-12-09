//! 经典 Windows 软件安装/卸载向导通用界面（纯 Win32 + ComCtl32 v6 视觉样式，DPI 自适应，无黑框）。
//!
//! 外观遵循经典 Windows 软件向导（InstallShield / Inno Setup / MSI 风格）：
//! - 顶部白色横幅（标题 + 副标题 + 右上角大肥鱼图标）与 1px 分隔线
//! - 中间内容区（目标目录路径 + 可勾选选项列表 + 状态文字 + 原生进度条）
//! - 底部 1px 分隔线与操作按钮栏（主操作按钮 / 取消 → 完成后切换为「完成」）
//! - 支持 `Tab` / `Shift+Tab` / `Space` / `Enter` / `Esc` / 助记键等完整对话框键盘导航

#![cfg(windows)]

use std::any::Any;
use std::cell::RefCell;
use std::sync::mpsc::{self, Receiver};

use windows::Win32::Foundation::{COLORREF, HINSTANCE, HWND, LPARAM, LRESULT, RECT, WPARAM};
use windows::Win32::Graphics::Gdi::{
    BeginPaint, CLEARTYPE_QUALITY, CLIP_DEFAULT_PRECIS, COLOR_BTNFACE, CreateFontW,
    CreateSolidBrush, DEFAULT_CHARSET, DeleteObject, EndPaint, FW_NORMAL, FW_SEMIBOLD, FillRect,
    GetStockObject, HBRUSH, HDC, HFONT, HGDIOBJ, OUT_DEFAULT_PRECIS, PAINTSTRUCT, SetBkColor,
    SetBkMode, SetTextColor, TRANSPARENT, WHITE_BRUSH,
};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::UI::Controls::{
    BST_CHECKED, ICC_PROGRESS_CLASS, ICC_STANDARD_CLASSES, INITCOMMONCONTROLSEX,
    InitCommonControlsEx, PBM_SETPOS, PBM_SETRANGE32, PROGRESS_CLASSW,
};
use windows::Win32::UI::HiDpi::{
    DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, GetDpiForSystem, SetProcessDpiAwarenessContext,
};
use windows::Win32::UI::WindowsAndMessaging::{
    BM_GETCHECK, BM_SETCHECK, BS_AUTOCHECKBOX, BS_DEFPUSHBUTTON, BS_PUSHBUTTON, CreateWindowExW,
    DI_NORMAL, DefWindowProcW, DestroyWindow, DispatchMessageW, DrawIconEx, GetClientRect,
    GetDlgCtrlID, GetMessageW, GetSystemMetrics, HICON, HMENU, IDC_ARROW, IDYES, IMAGE_ICON,
    IsDialogMessageW, LR_DEFAULTCOLOR, LoadCursorW, LoadImageW, MB_DEFBUTTON2, MB_ICONWARNING,
    MB_YESNO, MSG, MessageBoxW, PostMessageW, PostQuitMessage, RegisterClassExW, SM_CXSCREEN,
    SM_CYSCREEN, SW_HIDE, SW_SHOW, SendMessageW, SetWindowTextW, ShowWindow, TranslateMessage,
    WINDOW_EX_STYLE, WINDOW_STYLE, WM_APP, WM_CLOSE, WM_COMMAND, WM_CTLCOLORSTATIC, WM_DESTROY,
    WM_PAINT, WM_SETFONT, WNDCLASSEXW, WS_CAPTION, WS_CHILD, WS_DISABLED, WS_MINIMIZEBOX,
    WS_OVERLAPPED, WS_SYSMENU, WS_TABSTOP, WS_VISIBLE,
};
use windows::core::{HSTRING, PCWSTR, w};

const SS_LEFT: u32 = 0x0000;
const SS_PATHELLIPSIS: u32 = 0x4000;

// 与标准 Win32 对话框 IDOK / IDCANCEL 对齐，配合 IsDialogMessageW 支持 Enter / Esc / Tab / Alt 助记键
const ID_BTN_ACTION: isize = 1;
const ID_BTN_CANCEL: isize = 2;
const ID_CHK_BASE: isize = 100;
const ID_LBL_TITLE: isize = 301;
const ID_LBL_SUBTITLE: isize = 302;

const WM_PROGRESS: u32 = WM_APP + 1;
const WM_FINISHED: u32 = WM_APP + 2;

pub struct OptionItem {
    pub label: String,
    pub default_checked: bool,
    pub enabled: bool,
}

type ConfirmFn = Box<dyn Fn(&[bool]) -> Option<(String, String)>>;
type ProgressCallback<'a> = &'a mut dyn FnMut(u32, &str);
type WorkerFn =
    Box<dyn FnOnce(Vec<bool>, ProgressCallback<'_>) -> (String, Box<dyn Any + Send>) + Send>;

pub struct WizardSpec {
    pub window_title: String,
    pub banner_title: String,
    pub banner_subtitle: String,
    pub location_text: String,
    pub group_label: String,
    pub options: Vec<OptionItem>,
    pub ready_status: String,
    pub action_label: String,
    pub confirm_before_run: Option<ConfirmFn>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Phase {
    Ready,
    Running,
    Done,
}

struct WizardState {
    dpi: i32,
    phase: Phase,
    font_regular: HFONT,
    font_bold: HFONT,
    header_brush: HBRUSH,
    divider_brush: HBRUSH,
    icon: Option<HICON>,
    checkboxes: Vec<(HWND, bool)>,
    lbl_status: HWND,
    progress: HWND,
    btn_action: HWND,
    btn_cancel: HWND,
    confirm_before_run: Option<ConfirmFn>,
    worker: Option<WorkerFn>,
    progress_rx: Option<Receiver<(u32, String)>>,
    result_rx: Option<Receiver<(String, Box<dyn Any + Send>)>>,
    final_result: Option<Box<dyn Any + Send>>,
}

thread_local! {
    static STATE: RefCell<Option<WizardState>> = const { RefCell::new(None) };
}

fn s(px: i32, dpi: i32) -> i32 {
    (px * dpi + 48) / 96
}

fn enable_window(hwnd: HWND, enabled: bool) {
    unsafe {
        let _ = windows::Win32::UI::Input::KeyboardAndMouse::EnableWindow(hwnd, enabled);
    }
}

pub fn run_wizard<R, F>(spec: WizardSpec, worker: F) -> Option<R>
where
    R: Send + 'static,
    F: FnOnce(Vec<bool>, ProgressCallback<'_>) -> (String, R) + Send + 'static,
{
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        let icc = INITCOMMONCONTROLSEX {
            dwSize: size_of::<INITCOMMONCONTROLSEX>() as u32,
            dwICC: ICC_STANDARD_CLASSES | ICC_PROGRESS_CLASS,
        };
        let _ = InitCommonControlsEx(&icc);
    }

    let dpi = unsafe { GetDpiForSystem() }.max(96) as i32;
    let module = unsafe { GetModuleHandleW(None) }.unwrap_or_default();
    let hinstance = HINSTANCE(module.0);

    let icon = unsafe {
        LoadImageW(
            Some(hinstance),
            PCWSTR(std::ptr::without_provenance(1)),
            IMAGE_ICON,
            s(44, dpi),
            s(44, dpi),
            LR_DEFAULTCOLOR,
        )
        .ok()
        .map(|h| HICON(h.0))
    };
    let small_icon = unsafe {
        LoadImageW(
            Some(hinstance),
            PCWSTR(std::ptr::without_provenance(1)),
            IMAGE_ICON,
            s(16, dpi),
            s(16, dpi),
            LR_DEFAULTCOLOR,
        )
        .ok()
        .map(|h| HICON(h.0))
    };

    let class_name = w!("BigBlueFishClassicWizard");
    let wc = WNDCLASSEXW {
        cbSize: size_of::<WNDCLASSEXW>() as u32,
        lpfnWndProc: Some(wnd_proc),
        hInstance: hinstance,
        hIcon: icon.unwrap_or_default(),
        hIconSm: small_icon.unwrap_or_default(),
        hCursor: unsafe { LoadCursorW(None, IDC_ARROW) }.unwrap_or_default(),
        hbrBackground: HBRUSH((COLOR_BTNFACE.0 + 1) as *mut _),
        lpszClassName: class_name,
        ..Default::default()
    };
    unsafe { RegisterClassExW(&wc) };

    let win_w = s(548, dpi);
    let win_h = s(440, dpi);
    let screen_w = unsafe { GetSystemMetrics(SM_CXSCREEN) };
    let screen_h = unsafe { GetSystemMetrics(SM_CYSCREEN) };
    let x = ((screen_w - win_w) / 2).max(0);
    let y = ((screen_h - win_h) / 2).max(0);

    let style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    let hwnd = unsafe {
        CreateWindowExW(
            WINDOW_EX_STYLE(0),
            class_name,
            &HSTRING::from(&spec.window_title),
            style,
            x,
            y,
            win_w,
            win_h,
            None,
            None,
            Some(hinstance),
            None,
        )
    }
    .expect("创建经典向导窗口失败");

    let font_regular = make_font(-s(14, dpi), FW_NORMAL.0 as i32);
    let font_bold = make_font(-s(17, dpi), FW_SEMIBOLD.0 as i32);
    let header_brush = HBRUSH(unsafe { GetStockObject(WHITE_BRUSH) }.0);
    let divider_brush = unsafe { CreateSolidBrush(COLORREF(0x00D8_D8D8)) };

    let mut rc = RECT::default();
    let _ = unsafe { GetClientRect(hwnd, &mut rc) };
    let cw = rc.right - rc.left;
    let ch = rc.bottom - rc.top;

    // 1) 顶部白色经典向导横幅文字
    let lbl_title = create_child(
        hwnd,
        hinstance,
        w!("STATIC"),
        &spec.banner_title,
        WS_CHILD | WS_VISIBLE | WINDOW_STYLE(SS_LEFT),
        s(20, dpi),
        s(14, dpi),
        cw - s(96, dpi),
        s(24, dpi),
        ID_LBL_TITLE,
    );
    set_font(lbl_title, font_bold);

    let lbl_sub = create_child(
        hwnd,
        hinstance,
        w!("STATIC"),
        &spec.banner_subtitle,
        WS_CHILD | WS_VISIBLE | WINDOW_STYLE(SS_LEFT),
        s(20, dpi),
        s(41, dpi),
        cw - s(96, dpi),
        s(20, dpi),
        ID_LBL_SUBTITLE,
    );
    set_font(lbl_sub, font_regular);

    // 2) 中间内容区：目标目录 + 可勾选选项列表 + 状态 + 进度条
    let body_x = s(22, dpi);
    let body_w = cw - s(44, dpi);
    let mut y_cur = s(84, dpi);

    let lbl_loc = create_child(
        hwnd,
        hinstance,
        w!("STATIC"),
        &spec.location_text,
        WS_CHILD | WS_VISIBLE | WINDOW_STYLE(SS_LEFT | SS_PATHELLIPSIS),
        body_x,
        y_cur,
        body_w,
        s(20, dpi),
        0,
    );
    set_font(lbl_loc, font_regular);
    y_cur += s(28, dpi);

    let lbl_group = create_child(
        hwnd,
        hinstance,
        w!("STATIC"),
        &spec.group_label,
        WS_CHILD | WS_VISIBLE | WINDOW_STYLE(SS_LEFT),
        body_x,
        y_cur,
        body_w,
        s(20, dpi),
        0,
    );
    set_font(lbl_group, font_regular);
    y_cur += s(24, dpi);

    let mut checkboxes = Vec::with_capacity(spec.options.len());
    for (idx, item) in spec.options.iter().enumerate() {
        let chk = create_checkbox(
            hwnd,
            hinstance,
            &item.label,
            body_x + s(6, dpi),
            y_cur,
            body_w - s(6, dpi),
            s(22, dpi),
            ID_CHK_BASE + idx as isize,
            item.default_checked,
            item.enabled,
            font_regular,
        );
        checkboxes.push((chk, item.enabled));
        y_cur += s(26, dpi);
    }
    y_cur += s(8, dpi);

    let lbl_status = create_child(
        hwnd,
        hinstance,
        w!("STATIC"),
        &spec.ready_status,
        WS_CHILD | WS_VISIBLE | WINDOW_STYLE(SS_LEFT),
        body_x,
        y_cur,
        body_w,
        s(20, dpi),
        0,
    );
    set_font(lbl_status, font_regular);
    y_cur += s(24, dpi);

    let progress = create_child(
        hwnd,
        hinstance,
        PROGRESS_CLASSW,
        "",
        WS_CHILD | WS_VISIBLE,
        body_x,
        y_cur,
        body_w,
        s(18, dpi),
        0,
    );
    unsafe {
        SendMessageW(progress, PBM_SETRANGE32, Some(WPARAM(0)), Some(LPARAM(100)));
        SendMessageW(progress, PBM_SETPOS, Some(WPARAM(0)), Some(LPARAM(0)));
    }

    // 3) 底部经典按钮栏
    let btn_w = s(92, dpi);
    let btn_h = s(30, dpi);
    let btn_y = ch - s(42, dpi);
    let btn_cancel = create_child(
        hwnd,
        hinstance,
        w!("BUTTON"),
        "取消",
        WS_CHILD | WS_VISIBLE | WS_TABSTOP | WINDOW_STYLE(BS_PUSHBUTTON as u32),
        cw - s(18, dpi) - btn_w,
        btn_y,
        btn_w,
        btn_h,
        ID_BTN_CANCEL,
    );
    set_font(btn_cancel, font_regular);

    let btn_action = create_child(
        hwnd,
        hinstance,
        w!("BUTTON"),
        &spec.action_label,
        WS_CHILD | WS_VISIBLE | WS_TABSTOP | WINDOW_STYLE(BS_DEFPUSHBUTTON as u32),
        cw - s(18, dpi) - btn_w * 2 - s(10, dpi),
        btn_y,
        btn_w,
        btn_h,
        ID_BTN_ACTION,
    );
    set_font(btn_action, font_regular);

    let boxed_worker: WorkerFn = Box::new(move |choices, progress_cb| {
        let (summary, report) = worker(choices, progress_cb);
        (summary, Box::new(report))
    });

    STATE.with(|slot| {
        *slot.borrow_mut() = Some(WizardState {
            dpi,
            phase: Phase::Ready,
            font_regular,
            font_bold,
            header_brush,
            divider_brush,
            icon,
            checkboxes,
            lbl_status,
            progress,
            btn_action,
            btn_cancel,
            confirm_before_run: spec.confirm_before_run,
            worker: Some(boxed_worker),
            progress_rx: None,
            result_rx: None,
            final_result: None,
        });
    });

    let _ = unsafe { ShowWindow(hwnd, SW_SHOW) };

    let mut msg = MSG::default();
    while unsafe { GetMessageW(&mut msg, None, 0, 0) }.as_bool() {
        if !unsafe { IsDialogMessageW(hwnd, &msg) }.as_bool() {
            let _ = unsafe { TranslateMessage(&msg) };
            unsafe { DispatchMessageW(&msg) };
        }
    }

    STATE.with(|slot| {
        let state = slot.borrow_mut().take()?;
        unsafe {
            let _ = DeleteObject(HGDIOBJ(state.font_regular.0));
            let _ = DeleteObject(HGDIOBJ(state.font_bold.0));
            let _ = DeleteObject(HGDIOBJ(state.divider_brush.0));
        }
        state.final_result?.downcast::<R>().ok().map(|b| *b)
    })
}

#[allow(clippy::too_many_arguments)]
fn create_child(
    parent: HWND,
    hinstance: HINSTANCE,
    class: PCWSTR,
    text: &str,
    style: WINDOW_STYLE,
    x: i32,
    y: i32,
    w: i32,
    h: i32,
    id: isize,
) -> HWND {
    unsafe {
        CreateWindowExW(
            WINDOW_EX_STYLE(0),
            class,
            &HSTRING::from(text),
            style,
            x,
            y,
            w,
            h,
            Some(parent),
            Some(HMENU(id as *mut _)),
            Some(hinstance),
            None,
        )
    }
    .expect("创建子控件失败")
}

#[allow(clippy::too_many_arguments)]
fn create_checkbox(
    parent: HWND,
    hinstance: HINSTANCE,
    text: &str,
    x: i32,
    y: i32,
    w: i32,
    h: i32,
    id: isize,
    checked: bool,
    enabled: bool,
    font: HFONT,
) -> HWND {
    let mut style = WS_CHILD | WS_VISIBLE | WS_TABSTOP | WINDOW_STYLE(BS_AUTOCHECKBOX as u32);
    if !enabled {
        style |= WS_DISABLED;
    }
    let hwnd = create_child(parent, hinstance, w!("BUTTON"), text, style, x, y, w, h, id);
    set_font(hwnd, font);
    if checked {
        unsafe {
            SendMessageW(
                hwnd,
                BM_SETCHECK,
                Some(WPARAM(BST_CHECKED.0 as usize)),
                Some(LPARAM(0)),
            );
        }
    }
    hwnd
}

fn is_checked(hwnd: HWND) -> bool {
    let state =
        unsafe { SendMessageW(hwnd, BM_GETCHECK, Some(WPARAM(0)), Some(LPARAM(0))).0 as u32 };
    state == BST_CHECKED.0
}

fn set_font(hwnd: HWND, font: HFONT) {
    unsafe {
        SendMessageW(
            hwnd,
            WM_SETFONT,
            Some(WPARAM(font.0 as usize)),
            Some(LPARAM(1)),
        );
    }
}

fn make_font(height: i32, weight: i32) -> HFONT {
    unsafe {
        CreateFontW(
            height,
            0,
            0,
            0,
            weight,
            0,
            0,
            0,
            DEFAULT_CHARSET,
            OUT_DEFAULT_PRECIS,
            CLIP_DEFAULT_PRECIS,
            CLEARTYPE_QUALITY,
            0,
            w!("Microsoft YaHei UI"),
        )
    }
}

fn start_work(hwnd: HWND) {
    let task = STATE.with(|slot| {
        let mut borrow = slot.borrow_mut();
        let state = borrow.as_mut()?;
        if state.phase != Phase::Ready {
            return None;
        }
        let choices: Vec<bool> = state
            .checkboxes
            .iter()
            .map(|(chk, _)| is_checked(*chk))
            .collect();

        if let Some(confirm) = &state.confirm_before_run
            && let Some((title, message)) = confirm(&choices)
        {
            let answer = unsafe {
                MessageBoxW(
                    Some(hwnd),
                    &HSTRING::from(message),
                    &HSTRING::from(title),
                    MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2,
                )
            };
            if answer != IDYES {
                return None;
            }
        }

        let worker = state.worker.take()?;
        state.phase = Phase::Running;
        for (chk, _) in &state.checkboxes {
            enable_window(*chk, false);
        }
        enable_window(state.btn_action, false);
        enable_window(state.btn_cancel, false);

        let (ptx, prx) = mpsc::channel();
        let (rtx, rrx) = mpsc::channel();
        state.progress_rx = Some(prx);
        state.result_rx = Some(rrx);
        Some((choices, worker, ptx, rtx))
    });

    let Some((choices, worker, ptx, rtx)) = task else {
        return;
    };

    let hwnd_raw = hwnd.0 as usize;
    std::thread::spawn(move || {
        let mut emit = |pct: u32, msg: &str| {
            let _ = ptx.send((pct, msg.to_owned()));
            unsafe {
                let _ = PostMessageW(
                    Some(HWND(hwnd_raw as *mut _)),
                    WM_PROGRESS,
                    WPARAM(0),
                    LPARAM(0),
                );
            }
        };
        let result = worker(choices, &mut emit);
        let _ = rtx.send(result);
        unsafe {
            let _ = PostMessageW(
                Some(HWND(hwnd_raw as *mut _)),
                WM_FINISHED,
                WPARAM(0),
                LPARAM(0),
            );
        }
    });
}

extern "system" fn wnd_proc(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    match msg {
        WM_PAINT => {
            let mut ps = PAINTSTRUCT::default();
            let hdc = unsafe { BeginPaint(hwnd, &mut ps) };
            let mut rc = RECT::default();
            let _ = unsafe { GetClientRect(hwnd, &mut rc) };
            STATE.with(|slot| {
                let borrow = slot.borrow();
                let Some(state) = borrow.as_ref() else {
                    return;
                };
                let dpi = state.dpi;
                let header_h = s(70, dpi);
                let header_rc = RECT {
                    left: 0,
                    top: 0,
                    right: rc.right,
                    bottom: header_h,
                };
                unsafe {
                    FillRect(hdc, &header_rc, state.header_brush);
                }
                if let Some(icon) = state.icon {
                    let size = s(44, dpi);
                    let ix = rc.right - size - s(18, dpi);
                    let iy = (header_h - size) / 2;
                    let _ =
                        unsafe { DrawIconEx(hdc, ix, iy, icon, size, size, 0, None, DI_NORMAL) };
                }
                let top_line = RECT {
                    left: 0,
                    top: header_h,
                    right: rc.right,
                    bottom: header_h + 1,
                };
                unsafe { FillRect(hdc, &top_line, state.divider_brush) };
                let footer_y = rc.bottom - s(54, dpi);
                let bottom_line = RECT {
                    left: 0,
                    top: footer_y,
                    right: rc.right,
                    bottom: footer_y + 1,
                };
                unsafe { FillRect(hdc, &bottom_line, state.divider_brush) };
            });
            let _ = unsafe { EndPaint(hwnd, &ps) };
            LRESULT(0)
        }
        WM_CTLCOLORSTATIC => {
            let hdc = HDC(wparam.0 as *mut _);
            let ctrl = HWND(lparam.0 as *mut _);
            let ctrl_id = unsafe { GetDlgCtrlID(ctrl) as isize };
            if ctrl_id == ID_LBL_TITLE || ctrl_id == ID_LBL_SUBTITLE {
                unsafe {
                    SetBkMode(hdc, TRANSPARENT);
                    SetBkColor(hdc, COLORREF(0x00FF_FFFF));
                    SetTextColor(
                        hdc,
                        COLORREF(if ctrl_id == ID_LBL_TITLE {
                            0x001E_1E1E
                        } else {
                            0x0060_6060
                        }),
                    );
                }
                return STATE.with(|slot| {
                    slot.borrow()
                        .as_ref()
                        .map_or(LRESULT(0), |st| LRESULT(st.header_brush.0 as isize))
                });
            }
            unsafe { DefWindowProcW(hwnd, msg, wparam, lparam) }
        }
        WM_COMMAND => {
            let id = (wparam.0 & 0xFFFF) as isize;
            if id == ID_BTN_CANCEL {
                let can_close = STATE.with(|slot| {
                    slot.borrow()
                        .as_ref()
                        .is_none_or(|st| st.phase != Phase::Running)
                });
                if can_close {
                    let _ = unsafe { DestroyWindow(hwnd) };
                }
                return LRESULT(0);
            }
            if id == ID_BTN_ACTION {
                let phase = STATE.with(|slot| slot.borrow().as_ref().map(|st| st.phase));
                match phase {
                    Some(Phase::Ready) => start_work(hwnd),
                    Some(Phase::Done) => {
                        let _ = unsafe { DestroyWindow(hwnd) };
                    }
                    _ => {}
                }
                return LRESULT(0);
            }
            unsafe { DefWindowProcW(hwnd, msg, wparam, lparam) }
        }
        WM_PROGRESS => {
            STATE.with(|slot| {
                let borrow = slot.borrow();
                let Some(state) = borrow.as_ref() else {
                    return;
                };
                if let Some(rx) = &state.progress_rx {
                    while let Ok((pct, text)) = rx.try_recv() {
                        unsafe {
                            SendMessageW(
                                state.progress,
                                PBM_SETPOS,
                                Some(WPARAM(pct as usize)),
                                Some(LPARAM(0)),
                            );
                            let _ = SetWindowTextW(state.lbl_status, &HSTRING::from(text));
                        }
                    }
                }
            });
            LRESULT(0)
        }
        WM_FINISHED => {
            STATE.with(|slot| {
                let mut borrow = slot.borrow_mut();
                let Some(state) = borrow.as_mut() else {
                    return;
                };
                state.phase = Phase::Done;
                if let Some(rx) = state.result_rx.take()
                    && let Ok((summary, payload)) = rx.recv()
                {
                    unsafe {
                        SendMessageW(
                            state.progress,
                            PBM_SETPOS,
                            Some(WPARAM(100)),
                            Some(LPARAM(0)),
                        );
                        let _ = SetWindowTextW(state.lbl_status, &HSTRING::from(summary));
                    }
                    state.final_result = Some(payload);
                }
                unsafe {
                    let _ = ShowWindow(state.btn_cancel, SW_HIDE);
                    let _ = SetWindowTextW(state.btn_action, w!("完成"));
                }
                enable_window(state.btn_action, true);
            });
            LRESULT(0)
        }
        WM_CLOSE => {
            let can_close = STATE.with(|slot| {
                slot.borrow()
                    .as_ref()
                    .is_none_or(|st| st.phase != Phase::Running)
            });
            if can_close {
                let _ = unsafe { DestroyWindow(hwnd) };
            }
            LRESULT(0)
        }
        WM_DESTROY => {
            unsafe { PostQuitMessage(0) };
            LRESULT(0)
        }
        _ => unsafe { DefWindowProcW(hwnd, msg, wparam, lparam) },
    }
}
