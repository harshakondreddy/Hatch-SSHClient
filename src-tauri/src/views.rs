//! A terminal in a window of its own. That window is a second view: the main window goes on receiving everything,
//! so reconnect, questions and saved output work as before, and closing the view loses nothing.
use crate::{Core, Emit, lock};
use anyhow::{Result, anyhow};
use serde_json::{Value as V, json};

const HELD: usize = 8 << 20;
/// `emit` is None until the new window has loaded. Output is held for it until then.
pub struct View { emit: Option<Emit>, held: Vec<u8>, seed: V }

impl Core {
    /// From here on output is kept for the new window. The mark goes down the same road as the output, so the main
    /// window knows exactly where its picture of the history has to stop.
    pub(crate) fn pop(&self, id: u32) -> Result<()> {
        if !lock(&self.panes).contains_key(&id) { return Err(anyhow!("That terminal is closed")) }
        let mut views = lock(&self.views); views.insert(id, View { emit: None, held: vec![], seed: V::Null });
        self.event(json!({"ev":"popping","id":id})); Ok(())
    }
    /// What the new window starts from: the title, the look and the history as text.
    pub(crate) fn pop_seed(&self, id: u32, seed: V) -> Result<()> { lock(&self.views).get_mut(&id).ok_or_else(|| anyhow!("That terminal is closed"))?.seed = seed; Ok(()) }
    /// The theme, font or highlighting changed.
    pub(crate) fn pop_look(&self, id: u32, look: V) {
        if let Some(e) = lock(&self.views).get(&id).and_then(|v| v.emit.as_ref()) { e(0, json!({"ev":"look","look":look}).to_string().as_bytes()) }
    }
    /// The new window is ready: it gets its start and, from now on, the output.
    pub fn join(&self, id: u32, emit: Emit) -> Result<V> {
        let mut views = lock(&self.views); let v = views.get_mut(&id).ok_or_else(|| anyhow!("That terminal is closed"))?;
        if !v.held.is_empty() { emit(id, &std::mem::take(&mut v.held)) } v.emit = Some(emit); Ok(v.seed.clone())
    }
    /// Output for a terminal: to the main window and to its own window, with nothing able to slip in between.
    pub(crate) fn show(&self, id: u32, b: &[u8], main: &Emit) {
        let mut views = lock(&self.views); main(id, b); let Some(v) = views.get_mut(&id) else { return };
        match &v.emit { Some(e) => e(id, b), None => { v.held.extend_from_slice(b); if v.held.len() > 2 * HELD { v.held.drain(..v.held.len() - HELD); } } }
    }
    /// The window goes: the terminal is only in the main window again.
    pub fn leave(&self, id: u32) {
        let Some(v) = lock(&self.views).remove(&id) else { return };
        if let Some(e) = v.emit { e(0, json!({"ev":"gone","id":id}).to_string().as_bytes()) }
        self.event(json!({"ev":"popped_back","id":id}));
    }
}
