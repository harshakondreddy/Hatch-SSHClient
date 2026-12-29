//! The few telnet options a terminal needs: echo and character mode from the server, window size and terminal type
//! from us. Everything else is refused.
const IAC: u8 = 255; const DONT: u8 = 254; const DO: u8 = 253; const WONT: u8 = 252; const WILL: u8 = 251; const SB: u8 = 250; const SE: u8 = 240;
const ECHO: u8 = 1; const SGA: u8 = 3; const TTYPE: u8 = 24; const NAWS: u8 = 31;

#[derive(Default)] enum State { #[default] Data, Iac, Opt(u8), Sb, SbIac }
pub struct Telnet { state: State, sb: Vec<u8>, ours: [bool; 256], theirs: [bool; 256], size: (u16, u16) }

impl Telnet {
    pub fn new(cols: u16, rows: u16) -> Telnet { Telnet { state: State::Data, sb: vec![], ours: [false; 256], theirs: [false; 256], size: (cols, rows) } }
    /// The window size, once the server has asked for it.
    pub fn resize(&mut self, cols: u16, rows: u16) -> Vec<u8> { self.size = (cols, rows); if self.ours[NAWS as usize] { self.naws() } else { vec![] } }
    fn naws(&self) -> Vec<u8> { let mut v = vec![IAC, SB, NAWS]; for b in self.size.0.to_be_bytes().into_iter().chain(self.size.1.to_be_bytes()) { v.push(b); if b == IAC { v.push(IAC) } } v.extend([IAC, SE]); v }
    /// Splits what came in into text for the terminal and the answers to send back.
    pub fn read(&mut self, input: &[u8]) -> (Vec<u8>, Vec<u8>) {
        let (mut text, mut reply) = (Vec::with_capacity(input.len()), vec![]);
        for &b in input {
            match std::mem::take(&mut self.state) {
                State::Data => if b == IAC { self.state = State::Iac } else if b != 0 { text.push(b) },
                State::Iac => match b { IAC => text.push(IAC), DO | DONT | WILL | WONT => self.state = State::Opt(b), SB => { self.sb.clear(); self.state = State::Sb } _ => {} },
                State::Opt(verb) => self.option(verb, b, &mut reply),
                State::Sb => if b == IAC { self.state = State::SbIac } else { if self.sb.len() < 64 { self.sb.push(b) } self.state = State::Sb },
                State::SbIac => if b == SE { if self.sb.starts_with(&[TTYPE, 1]) { reply.extend([IAC, SB, TTYPE, 0]); reply.extend(b"xterm-256color"); reply.extend([IAC, SE]) } } else { if self.sb.len() < 64 { self.sb.push(b) } self.state = State::Sb },
            }
        }
        (text, reply)
    }
    // Answer only when something changes, so two sides cannot keep agreeing for ever.
    fn option(&mut self, verb: u8, o: u8, reply: &mut Vec<u8>) {
        let i = o as usize;
        match verb {
            DO => if [NAWS, TTYPE, SGA].contains(&o) { if !self.ours[i] { self.ours[i] = true; reply.extend([IAC, WILL, o]); if o == NAWS { reply.extend(self.naws()) } } } else { reply.extend([IAC, WONT, o]) },
            DONT => if self.ours[i] { self.ours[i] = false; reply.extend([IAC, WONT, o]) },
            WILL => if [ECHO, SGA].contains(&o) { if !self.theirs[i] { self.theirs[i] = true; reply.extend([IAC, DO, o]) } } else { reply.extend([IAC, DONT, o]) },
            _ => if self.theirs[i] { self.theirs[i] = false; reply.extend([IAC, DONT, o]) },
        }
    }
}
/// What is typed, as telnet wants it: Return is CR NUL, and byte 255 is doubled.
pub fn write(input: &[u8]) -> Vec<u8> { let mut v = Vec::with_capacity(input.len()); for &b in input { v.push(b); if b == b'\r' { v.push(0) } else if b == IAC { v.push(IAC) } } v }

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn negotiates_and_passes_text() {
        let mut t = Telnet::new(80, 24);
        let (text, reply) = t.read(&[IAC, DO, NAWS, IAC, WILL, ECHO, b'h', IAC]); assert_eq!(text, b"h"); assert_eq!(&reply[..3], &[IAC, WILL, NAWS]); assert!(reply.ends_with(&[IAC, DO, ECHO]));
        let (text, reply) = t.read(&[IAC, b'i', IAC, WILL, ECHO, IAC, SB, TTYPE, 1, IAC, SE]); assert_eq!(text, [255, b'i']); assert!(reply.starts_with(&[IAC, SB, TTYPE, 0]));
        assert_eq!(write(b"a\r"), b"a\r\0");
    }
}
#[cfg(test)]
#[path = "unit/telnet.rs"]
mod unit;
