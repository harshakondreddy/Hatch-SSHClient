use super::*;
#[test] fn targets_are_name_and_port() {
    assert_eq!(target("web:80").unwrap(), ("web".into(), 80)); assert_eq!(target(":80").unwrap(), ("localhost".into(), 80)); assert_eq!(target("[fd00::1]:443").unwrap(), ("fd00::1".into(), 443));
    for bad in ["web", "web:", "web:x", "web:70000", ""] { assert!(target(bad).is_err(), "{bad}") }
}
#[test] fn links_are_taken_apart() {
    let s = |u| split(u).map(|(a, b, c, d)| (a, b, c, d));
    assert_eq!(s("http://localhost:8080/x?y#z"), Some(("http", "localhost".into(), 8080, "/x?y#z")));
    assert_eq!(s("https://u:p@web"), Some(("https", "web".into(), 443, "")));
    assert_eq!(s("http://[::1]:90/"), Some(("http", "::1".into(), 90, "/")));
    assert_eq!(s("http://web?q=a@b"), Some(("http", "web".into(), 80, "?q=a@b")));
    for bad in ["ftp://x", "file:///etc/passwd", "javascript:alert(1)", "http://", "http://web:99999", "web"] { assert_eq!(s(bad), None, "{bad}") }
}
