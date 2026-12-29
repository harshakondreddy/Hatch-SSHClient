use super::*;
#[test] fn numbers_in_names_sort_by_value() {
    let mut v = vec!["f10", "f2", "F1", "f02", "a", "f", "f100000000000000000000", "f9"]; v.sort_by_cached_key(|n| natural(n));
    assert_eq!(v, ["a", "f", "F1", "f2", "f02", "f9", "f10", "f100000000000000000000"]);
}
#[test] fn a_part_file_name_always_fits() {
    for name in ["x".repeat(255), "é".repeat(127), "漢".repeat(85), "🦀".repeat(63), "a".into()] {
        let p = beside(&format!("/srv/{name}"), ".abcdef.part"); let file = p.rsplit('/').next().unwrap();
        assert!(file.len() <= 255 && p.starts_with("/srv/") && p.ends_with(".part"), "{} bytes", file.len());
    }
}
#[test] fn paths_join_and_end_in_their_name() {
    assert_eq!((join("/", "a"), join("/x", "a"), join("/x/", "a")), ("/a".into(), "/x/a".into(), "/x/a".into()));
    assert_eq!((base("/a/b"), base("/a/b/"), base("b")), ("b", "b", "b"));
}
#[test] fn only_text_is_opened_in_the_editor() {
    assert_eq!(as_text("é\r\n\u{feff}".into()).unwrap(), "é\r\n\u{feff}");
    assert!(as_text(vec![b'a', 0]).is_err()); assert!(as_text(vec![0xff, b'a']).is_err());
}
#[test] fn a_download_never_takes_a_name_in_use() {
    let d = std::env::temp_dir().join(format!("hatch-u-{}", crate::nonce())); std::fs::create_dir_all(&d).unwrap();
    let mut got = vec![];
    for n in ["a.tar.gz", "a.tar.gz", "a.tar.gz", ".profile", ".profile", "noext", "noext"] { let p = free(&d, n); std::fs::write(&p, b"").unwrap(); got.push(p.file_name().unwrap().to_string_lossy().into_owned()) }
    assert_eq!(got, ["a.tar.gz", "a.tar 2.gz", "a.tar 3.gz", ".profile", ".profile 2", "noext", "noext 2"]);
    // Two downloads at once are promised two names before either file exists.
    let (a, b) = (promise(&d, "new", &Default::default()), promise(&d, "NEW", &Default::default()));
    assert_ne!(a.0.to_string_lossy().to_lowercase(), b.0.to_string_lossy().to_lowercase());
    let _ = std::fs::remove_dir_all(d);
}
#[test] fn what_is_kept_for_a_resume_matches_only_its_own_source() {
    let k = key("u", "h", false, "/a/b", "/t");
    assert!(under(&k, "h", "/a/b") && under(&k, "h", "/a") && !under(&k, "h", "/a/bb") && !under(&k, "h", "/a/b/c") && !under(&k, "other", "/a/b"));
}
#[tokio::test] async fn a_half_is_carried_on_only_when_it_matches() {
    use std::io::Cursor;
    let src: Vec<u8> = (0..300_000u32).map(|i| (i % 251) as u8).collect(); let len = src.len() as u64;
    let k = |half: Vec<u8>| { let src = src.clone(); async move { let have = half.len() as u64; kept(&mut Cursor::new(half), have, &mut Cursor::new(src), len).await } };
    assert_eq!(k(src[..200_000].to_vec()).await, Some(200_000));
    assert_eq!(k(vec![]).await, None);
    assert_eq!(k([src.as_slice(), b"x"].concat()).await, None);
    let mut changed = src[..200_000].to_vec(); *changed.last_mut().unwrap() ^= 1; assert_eq!(k(changed).await, None);
    let mut changed = src[..200_000].to_vec(); changed[0] ^= 1; assert_eq!(k(changed).await, None);
}
/// Only the list is looked at here: nothing is ever asked to delete a real system folder.
#[test] fn system_folders_are_on_the_protected_list() {
    for p in ["", "/", "/etc", "/etc/", "/usr//", "/home", "/root", "/var", "/boot"] { assert!(PROTECTED.contains(&p.trim_end_matches('/')), "{p}") }
    for p in ["/etc/hosts", "/home/me", "/srv"] { assert!(!PROTECTED.contains(&p.trim_end_matches('/')), "{p}") }
}
