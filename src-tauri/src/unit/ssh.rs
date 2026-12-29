use super::*;
fn core() -> (Arc<Core>, PathBuf) { let d = std::env::temp_dir().join(format!("hatch-u-{}", nonce())); (Core::new(d.clone(), d.clone(), Arc::new(|_, _| {})).unwrap(), d) }
fn save(c: &Core, sheet: &str, rows: V) { lock(&c.store).put(sheet, rows.as_array().unwrap()).unwrap() }
fn host(c: &Core, id: &str) -> Host { c.host(id).unwrap() }

#[cfg(unix)]
#[test] fn a_quoted_word_reaches_the_shell_as_written() {
    for w in ["", "a b", "it's", "''", "$(echo no)", "`no`", "a;b|c&d", "-n", "\\", "\"", "line\nbreak", "* ? [x]", "é ✓ 漢", "'\\''"] {
        let o = std::process::Command::new("sh").arg("-c").arg(format!("printf %s {}", quote(w))).output().unwrap();
        assert_eq!(String::from_utf8_lossy(&o.stdout), w);
    }
}
#[test] fn a_typed_server_is_taken_apart() {
    let t = |s: &str| { let r = typed_row("i", s); (r["user"].clone(), r["address"].clone(), r["port"].clone()) };
    let is = |s: &str, u: &str, a: &str, p: &str| assert_eq!(t(s), (u.into(), a.into(), p.into()), "{s}");
    is("web", "", "web", "22"); is("ops@web:2200", "ops", "web", "2200"); is("a@b@web", "a@b", "web", "22");
    is("[fd00::1]:2222", "", "fd00::1", "2222"); is("fd00::1", "", "fd00::1", "22"); is("root@[::1]", "root", "::1", "22"); is("web:notaport", "", "web:notaport", "22");
}
#[test] fn logins_groups_and_the_default_jump_host_apply() {
    let (c, d) = core();
    save(&c, "Logins", json!([{"id":"L1","name":"ops","user":"ops","kind":"file","file":"~/.ssh/ops"}]));
    save(&c, "Groups", json!([{"id":"g","name":"prod","login":"L1","jump":"bastion","root":"yes","env":"A=1"}]));
    save(&c, "Hosts", json!([{"id":"b","name":"bastion","address":"10.0.0.1","group":"prod"}, {"id":"w","name":"web","group":"prod","env":"B=2"},
        {"id":"own","name":"own","user":"me","group":"prod","jump":"direct","login":"ask"}, {"id":"x","name":"x","user":"me"}]));
    let w = host(&c, "w"); assert_eq!((w.user.as_str(), w.key.as_str(), w.jump.as_str(), w.root, w.env.as_str()), ("ops", "~/.ssh/ops", "bastion", true, "A=1\nB=2"));
    // The jump host itself never goes through itself.
    assert_eq!(host(&c, "b").jump, "");
    let own = host(&c, "own"); assert_eq!((own.user.as_str(), own.jump.as_str(), own.login.as_str()), ("me", "", ""));
    let x = host(&c, "x"); assert_eq!((x.jump.as_str(), x.port, x.addr.as_str()), ("", 22, "x"));
    let _ = std::fs::remove_dir_all(d);
}
#[test] fn an_edited_server_is_not_the_same_connection() {
    let a = Host::from(&typed_row("a", "u@h:22")); let same_ = |f: fn(&mut Host)| { let mut b = a.clone(); f(&mut b); same(&a, &b) };
    assert!(same_(|b| b.name = "other".into()) && !same_(|b| b.port = 23) && !same_(|b| b.user = "v".into()) && !same_(|b| b.jump = "j".into()) && !same_(|b| b.proxy = "socks5://p:1".into()) && !same_(|b| b.forward = true));
}
