//! A terminal in a window of its own. That window is a second view: the main window goes on receiving everything,
//! so reconnect, questions and saved output work as before, and closing the view loses nothing.
use crate::{Core, Emit, lock};
use anyhow::{Result, anyhow};
use serde_json::{Value as V, json};

const HELD: usize = 2 << 20;
/// `emit` is None until the new window has loaded. Output is held for it until then.
pub struct View { emit: Option<Emit>, held: Vec<u8>, seed: V }

impl Core {
    /// `seed` is what the new window starts from: the title, the look and the history as text.
    pub(crate) fn pop(&self, id: u32, seed: V) -> Result<()> {
        if !lock(&self.panes).contains_key(&id) { return Err(anyhow!("That terminal is closed")) }
        lock(&self.views).insert(id, View { emit: None, held: vec![], seed }); Ok(())
    }
    /// The new window is ready: it gets its start and, from now on, the output.
    pub fn join(&self, id: u32, emit: Emit) -> Result<V> {
        let mut views = lock(&self.views); let v = views.get_mut(&id).ok_or_else(|| anyhow!("That terminal is closed"))?;
        if !v.held.is_empty() { emit(id, &std::mem::take(&mut v.held)) } v.emit = Some(emit); Ok(v.seed.clone())
    }
    pub(crate) fn mirror(&self, id: u32, b: &[u8]) {
        let mut views = lock(&self.views); let Some(v) = views.get_mut(&id) else { return };
        match &v.emit { Some(e) => e(id, b), None if v.held.len() < HELD => v.held.extend_from_slice(b), None => {} }
    }
    /// The window goes: the terminal is only in the main window again.
    pub fn leave(&self, id: u32) {
        let Some(v) = lock(&self.views).remove(&id) else { return };
        if let Some(e) = v.emit { e(0, json!({"ev":"gone","id":id}).to_string().as_bytes()) }
        self.event(json!({"ev":"popped_back","id":id}));
    }
}
