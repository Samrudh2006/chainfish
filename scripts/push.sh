#!/bin/sh
# Push HEAD to main, and prove origin has it. Refuse before doing anything if the
# credential does not work.
#
# The shape this exists for: commit first, push second, discover third that there is no
# working credential. That leaves a real commit on disk that is not on origin, which is the
# one state this repository's rules say must never exist - the work looks done to whoever
# made it and is invisible to everyone else.
#
#   scripts/push.sh --check    # prove the credential works, change nothing
#   scripts/push.sh            # push HEAD to main, then read the remote back
#
# It needs GIT_ASKPASS set to a program that answers for the token. It never reads an exit
# status alone: `git push` piped anywhere reports the pipe's status, and a push that failed
# can leave a shell looking successful, so the answer comes from ls-remote and from the
# sha at origin, not from a return code.
set -eu

BRANCH="${1:-main}"
case "$BRANCH" in
  --check) MODE=check; BRANCH=main ;;
  *) MODE=push ;;
esac

if [ -z "${GIT_ASKPASS:-}" ] || [ ! -x "${GIT_ASKPASS}" ]; then
  echo "refusing: GIT_ASKPASS is not set to an executable, so there is no credential to push with" >&2
  echo "          fetch the token, write the helper, then run this again" >&2
  exit 2
fi

root=$(git rev-parse --show-toplevel)
cd "$root"

# 1. does the credential work at all, before anything is committed into a corner.
# A read is not a proof: this repository is public, so ls-remote succeeds with no
# credential at all and a broken token would pass a read check. A dry-run push is the
# smallest thing that has to authenticate for write.
if ! dry=$(git push --dry-run --quiet origin "HEAD:$BRANCH" 2>&1); then
  case "$dry" in
    *non-fast-forward*|*rejected*|*"fetch first"*)
      echo "refusing: origin/$BRANCH has moved ahead of this clone" >&2
      echo "          nothing has been committed or pushed" >&2
      echo "          run: git fetch origin $BRANCH && git rebase origin/$BRANCH" >&2
      echo "          then run scripts/push.sh again" >&2
      echo "          rebase onto the remote-tracking ref, never FETCH_HEAD: a fetch that" >&2
      echo "          brings nothing new leaves FETCH_HEAD on an older ref, and rebasing onto" >&2
      echo "          it replays an already-landed commit onto a stale base" >&2
      exit 6 ;;
    *)
      echo "refusing: the credential cannot push to origin" >&2
      echo "          $dry" >&2
      echo "          nothing has been committed or pushed; fix the credential first" >&2
      exit 3 ;;
  esac
fi
echo "credential ok: a dry-run push to origin/$BRANCH is accepted (origin is at $(git ls-remote origin "refs/heads/$BRANCH" | cut -c1-12))"

if [ "$MODE" = "check" ]; then
  exit 0
fi

# 2. push, and do not trust the exit status of a piped command
head=$(git rev-parse HEAD)
if ! out=$(git push --quiet origin "HEAD:$BRANCH" 2>&1); then
  echo "push failed; HEAD $head is committed on disk and NOT on origin" >&2
  echo "  $out" >&2
  case "$out" in
    *non-fast-forward*|*rejected*|*"fetch first"*)
      echo "  origin moved between the preflight and the push: git fetch origin $BRANCH && git rebase origin/$BRANCH" >&2 ;;
    *)
      echo "  fix the credential and run scripts/push.sh again - do not make another commit first" >&2 ;;
  esac
  echo "  if a rebase stops with 'nothing to commit', do not delete .git/rebase-merge:" >&2
  echo "  run git rebase --abort, check git log -1 and git ls-remote, then push again" >&2
  exit 4
fi

# 3. read origin back and compare the shas
landed=$(git ls-remote origin "refs/heads/$BRANCH" | cut -f1)
if [ "$landed" != "$head" ]; then
  echo "push reported success and origin/$BRANCH is $landed, not $head: the commit is not on origin" >&2
  exit 5
fi
echo "origin/$BRANCH is now $head"
