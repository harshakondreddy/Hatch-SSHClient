use super::*;
#[cfg(unix)]
#[test] fn variables_of_a_server_never_run_a_command() {
    let d = std::env::temp_dir().join(format!("hatch-u-{}", crate::nonce())); std::fs::create_dir_all(&d).unwrap();
    let env = "A=$(touch X1)\nB=`touch X2`\nC=\"a\"; touch X3; \"\"\nD='$(touch X4)'\nE=$HOME/x\nexport F = spaced \n1BAD=1\nBA D=1\nG=a\\$(touch X5)\nH=\\\"; touch X6; \\\"\nnot a line\n";
    let out = std::process::Command::new("sh").arg("-c").arg(format!("{} printf '%s|' \"$A\" \"$D\" \"$E\" \"$F\"", exports(env))).current_dir(&d).env("HOME", "/h").output().unwrap();
    assert!(out.status.success(), "{}", String::from_utf8_lossy(&out.stderr));
    assert_eq!(String::from_utf8_lossy(&out.stdout), "$(touch X1)|$(touch X4)|/h/x|spaced|");
    assert_eq!(std::fs::read_dir(&d).unwrap().count(), 0, "a command ran");
    let _ = std::fs::remove_dir_all(d);
}
#[test] fn a_pasted_kubeconfig_file_goes_with_its_owner() {
    let d = std::env::temp_dir().join(format!("hatch-u-{}", crate::nonce()));
    let k = KeyFile::new(&d, "secret").unwrap(); let at = k.0.clone(); assert_eq!(std::fs::read_to_string(&at).unwrap(), "secret");
    #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; assert_eq!(std::fs::metadata(&at).unwrap().permissions().mode() & 0o777, 0o600) }
    drop(k); assert!(!at.exists()); let k = KeyFile::new(&d, "left").unwrap(); forget_keys(&d); assert!(!k.0.exists());
    let _ = std::fs::remove_dir_all(d);
}
