use super::*;
#[test] fn answers_and_text_do_not_depend_on_where_the_line_was_cut() {
    let data = [b'a', IAC, DO, NAWS, IAC, DO, TTYPE, b'b', IAC, WILL, ECHO, IAC, SB, TTYPE, 1, IAC, SE, IAC, IAC, 0, b'c', IAC, DO, 99, IAC, WILL, 99, IAC, DONT, NAWS];
    let run = |cut: usize| { let mut t = Telnet::new(255, 24); let (mut a, mut b) = t.read(&data[..cut]); let (c, d) = t.read(&data[cut..]); a.extend(c); b.extend(d); (a, b) };
    let whole = run(0); assert_eq!(whole.0, [b'a', b'b', 255, b'c']);
    for cut in 0..=data.len() { assert_eq!(run(cut), whole, "cut at {cut}") }
}
#[test] fn noise_and_endless_options_are_survived() {
    let mut t = Telnet::new(80, 24); let mut s = 12345u64;
    for _ in 0..2000 { let v: Vec<u8> = (0..97).map(|_| { s ^= s << 13; s ^= s >> 7; s ^= s << 17; if s % 3 == 0 { 250 + (s % 6) as u8 } else { s as u8 } }).collect(); let (_, r) = t.read(&v); assert!(r.len() < v.len() * 12); }
    assert!(t.sb.len() <= 64);
}
#[test] fn a_width_of_255_is_doubled() { let mut t = Telnet::new(80, 24); t.read(&[IAC, DO, NAWS]); assert_eq!(t.resize(255, 24), [IAC, SB, NAWS, 0, 255, 255, 0, 24, IAC, SE]); }
