use super::*;
#[test] fn only_kubernetes_names_reach_the_command_line() {
    for good in ["web-1", "kube-system", "a.b:c_d", ""] { assert!(name(good).is_ok(), "{good}") }
    for bad in ["-o", "a b", "a;rm", "$(x)", "a'b", "a\nb", "a/b"] { assert!(name(bad).is_err(), "{bad}") }
    assert!(name(&"a".repeat(254)).is_err());
}
#[test] fn ages_are_counted_from_the_time_kubectl_gives() {
    assert_eq!(seconds("1970-01-02T00:00:01Z"), Some(86401)); assert_eq!(seconds("2024-03-01T00:00:00Z"), Some(1709251200));
    let at = json!("2024-03-01T00:00:00Z"); let t = 1709251200;
    assert_eq!([since(&at, t + 90), since(&at, t + 600), since(&at, t + 7200), since(&at, t + 200_000), since(&at, t - 5), since(&V::Null, t), since(&json!("x"), t)], ["90s", "10m", "2h", "2d", "0s", "-", "-"]);
}
#[test] fn hidden_secrets_show_no_value() {
    let y = "apiVersion: v1\ndata:\n  password: c2VjcmV0\n  tls.crt: |\n    TE9ORw==\n\n    TU9SRQ==\nstringData:\n  token: plain-secret\nkind: Secret\nmetadata:\n  annotations:\n    kubectl.kubernetes.io/last-applied-configuration: |\n      {\"data\":{\"password\":\"c2VjcmV0\"}}\n  name: s\n";
    let out = cover(y);
    for secret in ["c2VjcmV0", "TE9ORw", "TU9SRQ", "plain-secret"] { assert!(!out.contains(secret), "{secret} in {out}") }
    for kept in ["password: (hidden", "token: (hidden", "kind: Secret", "name: s"] { assert!(out.contains(kept), "{kept} missing in {out}") }
}
#[test] fn a_table_is_read_and_a_broken_answer_is_not() {
    let j = r#"{"apiVersion":"v1","items":[{"metadata":{"name":"p","namespace":"n","deletionTimestamp":null},"spec":{"containers":[{}]},"status":{"phase":"Running","containerStatuses":[{"ready":false,"restartCount":3,"state":{"waiting":{"reason":"CrashLoopBackOff"}}}]}}],"kind":"List"}"#;
    let r = table(j, "pods", 0).unwrap(); assert_eq!((r[0]["status"].as_str(), r[0]["ready"].as_str(), r[0]["restarts"].as_u64()), (Some("CrashLoopBackOff"), Some("0/1"), Some(3)));
    for bad in ["", "{", "[]", "Error from server", r#"{"items":[1,"#] { assert!(table(bad, "pods", 0).is_err(), "{bad}") }
    for (k, _) in KINDS { assert_eq!(table(r#"{"items":[{}, {"metadata":null,"spec":5,"status":[]}]}"#, k, 0).unwrap().len(), 2, "{k}") }
}
#[test] fn where_the_output_ends_is_found() {
    let b = format!("motd\n{MARK}\nout\n{END}3\n"); assert_eq!(&b.as_bytes()[after(b.as_bytes()).unwrap()..][..3], b"out");
    assert_eq!(closing(b.as_bytes()).map(|x| x.1), Some(3)); assert_eq!(closing(b"out only"), None); assert_eq!(closing(format!("x\n{END}").as_bytes()), None);
}
