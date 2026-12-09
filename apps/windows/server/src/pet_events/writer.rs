//! 写线程：桌宠开着就把事件写过去，没开就丢掉、过一会儿再试。

use std::sync::mpsc::Receiver;

use super::PetEvent;
#[cfg(windows)]
use super::WordStatesFile;

#[cfg(not(windows))]
pub(super) fn run(receiver: &Receiver<PetEvent>) {
    while receiver.recv().is_ok() {}
}

#[cfg(windows)]
pub(super) fn run(receiver: &Receiver<PetEvent>) {
    match windows_pipe::name() {
        Ok(name) => run_on(receiver, &name, WordStatesFile::default_path()),
        Err(error) => {
            tracing::warn!(%error, "pet pipe name unavailable, pet events disabled");
        }
    }
}

/// 每拍：词状态文件变了就重读；没连上就试连，连着就探一下断没断。所以桌宠一开就连上，不用等用户打字。
#[cfg(windows)]
pub(super) fn run_on(receiver: &Receiver<PetEvent>, name: &str, words: Option<std::path::PathBuf>) {
    use std::sync::mpsc::RecvTimeoutError;
    use std::time::{Duration, Instant};

    const BEAT: Duration = Duration::from_secs(1);

    let mut words = words.map(WordStatesFile::new);
    let mut link = windows_pipe::Link::new(name);
    let mut beat = Instant::now();
    loop {
        // 按到点算而不是按空闲算：一直有事件也要按拍重读
        match receiver.recv_timeout(beat.saturating_duration_since(Instant::now())) {
            Ok(event) => link.send(&event),
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => return,
        }
        if Instant::now() >= beat {
            beat = Instant::now() + BEAT;
            if let Some(words) = &mut words {
                words.refresh();
            }
            link.beat();
        }
    }
}

#[cfg(windows)]
mod windows_pipe {
    use std::fs::{File, OpenOptions};
    use std::io::{self, Write};
    use std::os::windows::fs::OpenOptionsExt;
    use std::os::windows::io::AsRawHandle;

    use bbf_platform::pipe::{CLIENT_QOS, UserSid};
    use windows::Win32::Foundation::{ERROR_SUCCESS, HANDLE, HLOCAL, LocalFree};
    use windows::Win32::Security::Authorization::{GetSecurityInfo, SE_KERNEL_OBJECT};
    use windows::Win32::Security::{OWNER_SECURITY_INFORMATION, PSECURITY_DESCRIPTOR, PSID};
    use windows::Win32::Storage::FileSystem::{FILE_WRITE_DATA, READ_CONTROL, SYNCHRONIZE};

    use super::PetEvent;

    /// 与桌宠的那条连接。
    pub(super) struct Link {
        name: String,

        pipe: Option<File>,

        /// 最近一次的中英模式：刚连上先报它，桌宠不用等下一次切换。
        mode: Option<bool>,
    }

    impl Link {
        pub(super) fn new(name: &str) -> Self {
            Self {
                name: name.to_owned(),
                pipe: None,
                mode: None,
            }
        }

        /// 发一条；连接断了就当场重连补发，桌宠不在才丢。
        pub(super) fn send(&mut self, event: &PetEvent) {
            if let PetEvent::Mode(english) = event {
                self.mode = Some(*english);
            }
            if self.write(event) {
                return;
            }
            // 没连上时只在按拍里试连：桌宠没开的话，不为每个键去敲一次门
            if self.pipe.take().is_some() && self.connect() {
                self.write(event);
            }
        }

        pub(super) fn beat(&mut self) {
            if self.pipe.is_some() && !self.write(&PetEvent::Ping) {
                self.pipe = None;
            }
            if self.pipe.is_none() {
                self.connect();
            }
        }

        fn connect(&mut self) -> bool {
            self.pipe = connect(&self.name);
            if let Some(english) = self.mode
                && self.pipe.is_some()
                && !self.write(&PetEvent::Mode(english))
            {
                self.pipe = None;
            }
            self.pipe.is_some()
        }

        fn write(&mut self, event: &PetEvent) -> bool {
            self.pipe
                .as_mut()
                .is_some_and(|file| file.write_all(event.to_line().as_bytes()).is_ok())
        }
    }

    pub(super) fn name() -> io::Result<String> {
        Ok(format!(
            r"\\.\pipe\bigbluefish-pet-{}",
            UserSid::current()?.to_sddl()?
        ))
    }

    /// 连桌宠的管道，并核对管道的所有者就是本用户：别的用户抢先建了同名管道也收不到东西。
    /// 模拟级别限在识别级，对方拿不到本进程的身份去做事。
    fn connect(name: &str) -> Option<File> {
        let file = OpenOptions::new()
            .access_mode(FILE_WRITE_DATA.0 | READ_CONTROL.0 | SYNCHRONIZE.0)
            .security_qos_flags(CLIENT_QOS)
            .open(name)
            .ok()?;
        let trusted = owner(HANDLE(file.as_raw_handle()))
            .is_some_and(|owner| UserSid::current().is_ok_and(|me| owner == me));
        if !trusted {
            tracing::warn!("pet pipe belongs to someone else, not connecting");
        }
        trusted.then_some(file)
    }

    /// 管道对象的所有者。
    fn owner(pipe: HANDLE) -> Option<UserSid> {
        let mut owner = PSID::default();
        let mut descriptor = PSECURITY_DESCRIPTOR::default();
        // SAFETY: 出参都是本地变量；`owner` 指进 `descriptor`，拷完再释放
        unsafe {
            let status = GetSecurityInfo(
                pipe,
                SE_KERNEL_OBJECT,
                OWNER_SECURITY_INFORMATION,
                Some(&mut owner),
                None,
                None,
                None,
                Some(&mut descriptor),
            );
            if status != ERROR_SUCCESS {
                return None;
            }
            let sid = UserSid::copy(owner);
            let _ = LocalFree(Some(HLOCAL(descriptor.0)));
            sid
        }
    }
}
