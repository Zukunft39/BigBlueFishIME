//! 整句的逐词提示：整句没有现成译词，给排在最前的那条标出其中几个词的英文（`but · seem`），只是词义提示，不是译文。
//!
//! 只加在自绘窗的帧里，借候选的 `reading` 带过去；不碰 `translation`：那是修饰键 + 数字会打出去、生词会记的东西。

use bbf_core::{Candidate, CandidateKind, CandidateList, Engine};
use bbf_platform::protocol::Frame;

use crate::dispatch::Router;

/// 一个词最多几个字。
const MAX_WORD: usize = 8;

/// 词从几个字起算长词。
const LONG_WORD: usize = 4;

/// 整句超过这么多字就不提示：既放不下，也不值得每键去切。
const MAX_SENTENCE: usize = 24;

/// 最多提示几个词、共几个字母。
const MAX_HINTS: usize = 4;
const MAX_CHARS: usize = 32;

impl Router {
    pub(super) fn hint_sentence(&self, frame: &mut Frame) {
        if frame.page != 0 || frame.columns > 0 {
            return;
        }
        let Some(lead) = frame.candidates.items.first_mut() else {
            return;
        };
        if !hintable(lead) || lead.translation.is_some() || lead.reading.is_some() {
            return;
        }
        let mut cache = self.sentence_hint.borrow_mut();
        if cache.0 != lead.text {
            *cache = (lead.text.clone(), hint(&self.engine, &lead.text));
        }
        lead.reading.clone_from(&cache.1);
    }
}

/// 会带逐词提示的候选：整句，以及词库与造词收进来的长词（打过的整句会被记成词）。画候选行时也按它认提示。
pub(crate) fn hintable(candidate: &Candidate) -> bool {
    match candidate.kind {
        CandidateKind::Sentence | CandidateKind::Generated => true,
        CandidateKind::Chinese => candidate.text.chars().count() >= LONG_WORD,
        _ => false,
    }
}

/// 切成词数最少的一种切法，取其中两字以上、有译词的。
fn hint(engine: &Engine, text: &str) -> Option<String> {
    let chars: Vec<char> = text.chars().collect();
    let count = chars.len();
    if !(2..=MAX_SENTENCE).contains(&count) {
        return None;
    }
    let mut spans = Vec::new();
    let mut words = CandidateList::default();
    for start in 0..count {
        for end in start + 2..=count.min(start + MAX_WORD) {
            spans.push((start, end));
            words.items.push(word(chars[start..end].iter().collect()));
        }
    }
    engine.annotate(&mut words);
    // best[j]：前 j 个字的（代价，最后一个词从哪起，它的译词）；单字比词贵一点，宁可成词
    let mut best: Vec<(usize, usize, Option<&str>)> = vec![(0, 0, None)];
    for end in 1..=count {
        let mut pick = (best[end - 1].0 + 11, end - 1, None);
        for (index, &(start, stop)) in spans.iter().enumerate() {
            if stop != end {
                continue;
            }
            let sense = words.items[index]
                .translation
                .as_ref()
                .and_then(|t| t.senses().first());
            if let Some(sense) = sense
                && best[start].0 + 10 < pick.0
            {
                pick = (best[start].0 + 10, start, Some(sense.text.as_str()));
            }
        }
        best.push(pick);
    }
    let mut senses = Vec::new();
    let mut end = count;
    while end > 0 {
        let (_, start, sense) = best[end];
        senses.extend(sense);
        end = start;
    }
    senses.reverse();
    let total = senses.len();
    let mut shown = String::new();
    let mut used = 0;
    for sense in senses.into_iter().take(MAX_HINTS) {
        let next = if used == 0 {
            sense.to_owned()
        } else {
            format!("{shown} · {sense}")
        };
        if used > 0 && next.chars().count() > MAX_CHARS {
            break;
        }
        shown = next;
        used += 1;
    }
    if used == 0 {
        return None;
    }
    if used < total {
        shown.push_str(" …");
    }
    Some(shown)
}

fn word(text: String) -> Candidate {
    Candidate {
        text,
        kind: CandidateKind::Chinese,
        syllables: Vec::new(),
        reading: None,
        translation: None,
        aux_code: None,
    }
}
