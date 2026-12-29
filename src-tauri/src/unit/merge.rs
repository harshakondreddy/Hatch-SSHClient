use super::*;
fn rows(v: &[(&str, &[(&str, &str)])]) -> Rows { v.iter().map(|(i, c)| (i.to_string(), c.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect())).collect() }
#[test] fn each_side_keeps_its_own_changes() {
    let base = rows(&[("a", &[("n", "1"), ("p", "22")]), ("b", &[("n", "b")]), ("c", &[("n", "c")])]);
    let mine = rows(&[("a", &[("n", "2"), ("p", "22")]), ("c", &[("n", "c2")]), ("d", &[("n", "new")])]);
    let file = rows(&[("a", &[("n", "1"), ("p", "23")]), ("b", &[("n", "b")]), ("e", &[("n", "typed")])]);
    let (out, bad) = merge(&base, &mine, &file);
    assert_eq!(out, rows(&[("a", &[("n", "2"), ("p", "23")]), ("c", &[("n", "c2")]), ("d", &[("n", "new")]), ("e", &[("n", "typed")])]));
    // Deleted here and untouched there goes; deleted there but edited here is kept and reported.
    assert_eq!(bad, [Conflict::DeletedVsEdited { id: "c".into() }]);
}
#[test] fn the_app_wins_a_cell_both_changed() {
    let (b, m, t) = (rows(&[("a", &[("n", "1")])]), rows(&[("a", &[("n", "2")])]), rows(&[("a", &[("n", "3")])]));
    let (out, bad) = merge(&b, &m, &t); assert_eq!(out["a"]["n"], "2"); assert_eq!(bad.len(), 1);
}
