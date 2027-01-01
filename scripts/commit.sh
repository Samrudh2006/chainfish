#!/bin/sh
# Commit as him, with the identity set here rather than typed, and refuse before writing.
#
# This environment runs git with core.hooksPath=/dev/null on the command line, and a
# command-line config beats .git/config, so the pre-commit hook in .githooks never runs in
# this clone unless a later -c on the same command line re-enables it, which this script does
# not do: the identity here is enforced by this script, not by the hook. The hook stays wired for clones where hooks do run; this script is what
# enforces the identity where they do not.
#
# It sets all four identity variables itself, so there is no place left to type the name;
# it checks the staged identity before committing and refuses with the wrong value named;
# it commits; then it reads the commit back and fails if the name on it is not his.
#
#   scripts/commit.sh -F message.txt
#   scripts/commit.sh -m "one line"
set -eu

NAME="Venkata Satya Samrudh Dwivedula"
EMAIL="samrudhdwivedula12@gmail.com"

export GIT_AUTHOR_NAME="$NAME" GIT_AUTHOR_EMAIL="$EMAIL"
export GIT_COMMITTER_NAME="$NAME" GIT_COMMITTER_EMAIL="$EMAIL"

root=$(git rev-parse --show-toplevel)
cd "$root"

# 1. what the commit would carry, before it exists
staged_name=$(git config user.name || true)
staged_email=$(git config user.email || true)
if [ "$staged_name" != "$NAME" ] || [ "$staged_email" != "$EMAIL" ]; then
  echo "refusing: the repository identity is '$staged_name <$staged_email>'" >&2
  echo "          it must be '$NAME <$EMAIL>'; run:" >&2
  echo "          git config user.name \"$NAME\" && git config user.email \"$EMAIL\"" >&2
  exit 1
fi

# 2. nothing unstaged that a commit would leave behind
# The lane stages; this line is what makes that staging true. git add skips a file whose stat
# the index remembers (this box sets core.checkStat=false) and skips an assume-unchanged path
# whatever its bytes are, so check_staged can refuse work the lane did stage - and a lane that is
# refused here commits by hand instead, which is how the two unmarked commits this repo now waives
# came about. index_repair compares the index blob with the hash of the bytes on disk and stages
# what differs, so a refusal below means the repair failed rather than that the lane should retry.
python3 scripts/index_repair.py || exit $?
python3 scripts/check_staged.py --intends-all

# 3. commit, then read it back
#
# The hook is enabled for this one command (-c beats the environment's core.hooksPath=/dev/null)
# and the commit is marked, so a commit made by hand is visibly different from one made here and
# scripts/check_commit_identity.py can fail on it.
export CHAINFISH_COMMIT_SCRIPT=1
before=$(git rev-parse HEAD 2>/dev/null || echo "")
# A refusal that is not true is worse than a pass: the next run treats the work as not done and
# does it twice. So a failed commit is read back before anything is said about it - if HEAD moved,
# the commit exists and the error was in the command's report, not in the repository.
if ! git -c core.hooksPath=.githooks commit --trailer "Committed-by: scripts/commit.sh" "$@"; then
  after=$(git rev-parse HEAD 2>/dev/null || echo "")
  if [ -n "$after" ] && [ "$after" != "$before" ]; then
    echo "the commit exists despite the error above: $after" >&2
    echo "          the failure was in that command's report, not in the commit; do not re-run it" >&2
    git log -1 --format='          %h %an <%ae> / %cn <%ce>' >&2
    exit 0
  fi
  echo "no commit was created: HEAD is still $before" >&2
  exit 1
fi
read_back=$(git log -1 --format='%an <%ae> / %cn <%ce>')
echo "$read_back"
case "$read_back" in
  "$NAME <$EMAIL> / $NAME <$EMAIL>") ;;
  *) echo "the commit carries the wrong identity: $read_back" >&2; exit 1 ;;
esac
