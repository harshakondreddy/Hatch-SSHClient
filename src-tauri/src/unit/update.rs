use super::*;
#[test] fn versions_compare_by_number() {
    assert!(newer("0.4.10", "0.4.9") && newer("1.0.0", "0.9.9") && !newer("0.4.6", "0.4.6") && !newer("0.4.5", "0.4.6") && !newer("", "0.1"));
}
#[test] fn only_the_list_of_changes_is_shown() { assert_eq!(notes("Hi\n- not this\n## Changes\n\n- one\n  - two\ntext"), ["one", "two"]); assert!(notes("no list").is_empty()); }
