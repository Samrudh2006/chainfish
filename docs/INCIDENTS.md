# Incidents

One entry per fault that was found in the wild rather than in a test. Each says what broke, how
it was found, what changed, and what a reader should know before reading the diff.

## 2026-12-30 - a renormalise commit that changes no data

Commit `904a9d4` adds `.gitattributes` with `* text=auto eol=lf` and renormalises two files,
`eval/labelled.csv` and `eval/labelled-eml.csv`. Its diff reads as 535 insertions and 529
deletions. Nothing changed in the data: the rows are identical and only the line terminators
moved from CRLF to LF.

Why it was needed: the first CI run of the guard profile failed on both `windows-latest` legs
and nowhere else, because a Windows checkout converts line endings and `scripts/check_staged.py`
compares bytes, so it reported two files nobody had changed. The guard was right; the checkout
was the difference. Pinning the bytes on every platform is what makes that guard meaningful in
the build.

What a reader should take from it: if a diff here looks large and touches a CSV, check whether it
is line endings before assuming the data moved. `git diff --ignore-cr-at-eol` answers it in one
command.

## The rule that came out of the night, for every repo

A clean working tree proves nothing about the store. In one lane the working tree was completely
correct while the tree object itself was missing; `git status` was calm and the repository was
not. So after any announced sandbox restart, or any command that was interrupted, run
`git fsck --connectivity-only` in every repository you touched before any further git write.

Assume any git write may be interrupted by a pause rather than only by a time limit: clone and
fetch into a fresh path, never repair a damaged store in place (format-patch the commits, clone
fresh elsewhere, `git am`, push from there), and treat `git gc`, `git repack` and a renormalise
over a large tree as writes that need room and quiet.
