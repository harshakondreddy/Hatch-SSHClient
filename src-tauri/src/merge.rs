//! Three-way merge of sheet rows by id: base = last loaded, mine = app, theirs = file on disk.
use std::collections::BTreeMap; pub type Row = BTreeMap<String, String>; pub type Rows = BTreeMap<String, Row>;
#[derive(Debug, PartialEq)] pub enum Conflict { Cell { id: String, col: String, mine: String, theirs: String }, DeletedVsEdited { id: String } }
pub fn merge(base: &Rows, mine: &Rows, theirs: &Rows) -> (Rows, Vec<Conflict>) { let (mut out, mut bad) = (Rows::new(), vec![]); let ids: std::collections::BTreeSet<_> = base.keys().chain(mine.keys()).chain(theirs.keys()).collect();
  for id in ids { match (base.get(id), mine.get(id), theirs.get(id)) { (_, None, None) => {} (None, Some(r), None) | (None, None, Some(r)) => { out.insert(id.clone(), r.clone()); }
    (Some(b), Some(r), None) | (Some(b), None, Some(r)) => if r != b { bad.push(Conflict::DeletedVsEdited { id: id.clone() }); out.insert(id.clone(), r.clone()); },
    (b, Some(m), Some(t)) => { let e = Row::new(); let b = b.unwrap_or(&e); let mut r = Row::new(); for c in m.keys().chain(t.keys()) { let g = |x: &Row| x.get(c).cloned().unwrap_or_default(); let (bv, mv, tv) = (g(b), g(m), g(t));
        let v = if mv == tv || tv == bv { mv } else if mv == bv { tv } else { if !bad.iter().any(|x| matches!(x, Conflict::Cell { id: i, col, .. } if i == id && col == c)) { bad.push(Conflict::Cell { id: id.clone(), col: c.clone(), mine: mv.clone(), theirs: tv }) } mv }; r.insert(c.clone(), v); } out.insert(id.clone(), r); } } } (out, bad) }
#[cfg(test)]
#[path = "unit/merge.rs"]
mod unit;
