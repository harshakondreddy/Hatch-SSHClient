use super::*; use serde_json::json;
fn dir() -> PathBuf { std::env::temp_dir().join(format!("hatch-u-{}", new_id())) }
#[test] fn text_stays_text_and_many_rows_stay_in_order() {
    let d = dir(); let p = d.join("hosts.xlsx"); let mut s = Store::open(p.clone()).unwrap();
    let odd = ["=HYPERLINK(\"http://x\")", "+1", "-2", "@x", "0007", "1e9", "TRUE", "é ✓ 漢 🦀", "two\nlines", "  spaced  ", "<a&b>", "2026-01-01", "_x000D_"];
    let rows: Vec<V> = (0..3000).map(|i| json!({"id":format!("h{i}"),"name":odd[i % odd.len()],"notes":format!("n{i}")})).collect();
    s.put("Hosts", &rows).unwrap(); let back = Store::open(p).unwrap().rows("Hosts"); assert_eq!(back.len(), 3000);
    for (i, r) in back.iter().enumerate() { assert_eq!((r["id"].as_str(), r["name"].as_str()), (format!("h{i}").as_str(), odd[i % odd.len()]), "row {i}") }
    let _ = fs::remove_dir_all(d);
}
#[test] fn too_long_a_text_is_refused_and_nothing_is_lost() {
    let d = dir(); let p = d.join("hosts.xlsx"); let mut s = Store::open(p.clone()).unwrap(); s.put("Snippets", &[json!({"id":"a","name":"keep"})]).unwrap();
    assert!(s.put("Snippets", &[json!({"id":"a","name":"x".repeat(33_000)})]).is_err()); assert_eq!(Store::open(p).unwrap().rows("Snippets")[0]["name"], "keep");
    let _ = fs::remove_dir_all(d);
}
#[test] fn a_copied_server_takes_its_password_and_the_window_flag_is_not_kept() {
    let d = dir(); let mut s = Store::open(d.join("hosts.xlsx")).unwrap(); s.put("Hosts", &[json!({"id":"a","name":"one","password":"p"})]).unwrap();
    s.put("Hosts", &[json!({"id":"a","name":"one","pw":true}), json!({"id":"b","name":"two","from":"a"}), json!({"id":"c","name":"three","from":"a","password":""})]).unwrap();
    let r = s.rows("Hosts"); assert_eq!((r[0]["password"].as_str(), r[1]["password"].as_str()), ("p", "p")); assert!(!r[2].contains_key("password") && !r[0].contains_key("pw") && !r[1].contains_key("from"));
    let _ = fs::remove_dir_all(d);
}
/// Excel lets others read the file it has open, but not replace it.
#[cfg(windows)]
#[test] fn a_file_held_open_by_another_program_says_so_and_is_kept() {
    use std::os::windows::fs::OpenOptionsExt;
    let d = dir(); let p = d.join("hosts.xlsx"); let mut s = Store::open(p.clone()).unwrap(); s.put("Snippets", &[json!({"id":"a","name":"before"})]).unwrap();
    let held = fs::OpenOptions::new().read(true).write(true).share_mode(1).open(&p).unwrap();
    let e = s.put("Snippets", &[json!({"id":"a","name":"after"})]).unwrap_err().to_string(); assert!(e.contains("open in another program"), "{e}");
    assert_eq!(s.rows("Snippets")[0]["name"], "before"); drop(held);
    assert!(!p.with_extension("tmp.xlsx").exists()); s.put("Snippets", &[json!({"id":"a","name":"after"})]).unwrap(); assert_eq!(Store::open(p).unwrap().rows("Snippets")[0]["name"], "after");
    let _ = fs::remove_dir_all(d);
}
