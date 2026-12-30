use super::*;
fn rng(mut s: u64) -> impl FnMut(usize) -> usize { move |n| { s ^= s << 13; s ^= s >> 7; s ^= s << 17; (s % n as u64) as usize } }
fn core() -> (Arc<Core>, PathBuf) { let d = std::env::temp_dir().join(format!("hatch-u-{}", nonce())); (Core::new(d.clone(), d.clone(), Arc::new(|_, _| {})).unwrap(), d) }
/// What a log of these bytes holds, fed in pieces of the sizes given.
fn logged(data: &[u8], mut size: impl FnMut() -> usize) -> String {
    let (c, d) = core(); let mut l = Log::start(&c, "box").unwrap(); let mut at = 0;
    while at < data.len() { let n = size().max(1).min(data.len() - at); l.add(&data[at..at + n]); at += n }
    drop(l); let id = list(&c)[0]["id"].as_str().unwrap().to_string(); let t = read(&c, &id).unwrap().as_str().unwrap().to_string(); let _ = fs::remove_dir_all(d); t
}
#[test] fn output_cut_anywhere_reads_the_same_and_nothing_panics() {
    let bits: [&[u8]; 16] = [b"abc", b" ", "é✓".as_bytes(), b"\r", b"\n", b"\x08", b"\x1b[", b"2K", b"5D", b"3C", b"999P", b"4@", b"?1049h", b"?1049l", b"\x1b]0;t\x07", b"\x1b"];
    for seed in 1..60 {
        let mut r = rng(seed * 7919); let data: Vec<u8> = (0..300).flat_map(|_| bits[r(bits.len())].to_vec()).collect();
        let whole = logged(&data, || usize::MAX); let mut r2 = rng(seed); assert_eq!(logged(&data, move || r2(7)), whole, "seed {seed}");
        let noise: Vec<u8> = (0..2000).map(|_| r(256) as u8).collect(); logged(&noise, || 13);
    }
}
#[test] fn a_server_cannot_grow_one_line_without_end() {
    let (c, d) = core(); let mut l = Log::start(&c, "box").unwrap(); l.add(b"x");
    for _ in 0..2000 { l.add(b"\x1b[512@") }
    assert!(l.line.len() <= 17 << 10, "the line holds {} bytes", l.line.len());
    drop(l); let _ = fs::remove_dir_all(d);
}
#[test] fn search_stops_at_200_lines_and_a_log_in_use_stays() {
    let (c, d) = core(); let mut l = Log::start(&c, "box").unwrap(); for i in 0..500 { l.add(format!("Needle {i}\n").as_bytes()) }
    let f = find(&c, "needle").unwrap(); assert_eq!((f["hits"].as_array().unwrap().len(), f["more"].as_bool()), (200, Some(true)));
    assert!(find(&c, "  ").unwrap()["hits"].as_array().unwrap().is_empty());
    let id = list(&c)[0]["id"].as_str().unwrap().to_string(); assert!(drop_logs(&c, &id).is_err()); drop_logs(&c, "").unwrap(); assert_eq!(list(&c).as_array().unwrap().len(), 1);
    drop(l); drop_logs(&c, &id).unwrap(); assert!(list(&c).as_array().unwrap().is_empty()); let _ = fs::remove_dir_all(d);
}
