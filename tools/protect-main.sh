#!/bin/sh
# Set the rules for `main` on GitHub. Once, after the first release:
#
#     sh tools/protect-main.sh --dry-run    prints what it would send, and sends nothing
#     sh tools/protect-main.sh              sets the rules. It needs `gh`, signed in as an owner of the repository
#
# 1. Nobody can delete `main` or force a push to it, not even an owner.
# 2. Whatever comes into `main` comes with a pull request and green checks, as one single commit, and nobody pushes to it, not even an owner.
#
# "All checks" and "Your rights and ours" have to be green, the Mac's tests among them, and the branch has to have the newest `main` in it. So what is merged
# is exactly what was checked, and nothing has to run again afterwards. If no Mac comes at GitHub's for hours, an owner can merge
# without: that is what `bypass_actors` is for, and it holds for pull requests only. With many people at work, look at GitHub's
# merge queue instead of the up-to-date branch. No approval is asked for: nobody can approve a pull request of their own, and as
# long as there is one owner, nobody else can merge. With a second one, make `required_approving_review_count` 1 and
# `require_code_owner_review` true.
#
# Run it again after a change here: it writes over the rules with the same names, and leaves all others alone.
set -eu
repo=afterlight-engineering/open-maker

dry=
case "${1:-}" in
  '') ;;
  --dry-run) dry=yes ;;
  *) echo "It knows only --dry-run." >&2; exit 1 ;;
esac

rule() {
  name=$1
  sent=$(cat)
  if [ -n "$dry" ]; then
    printf 'It would create this in %s, or write over the rule of the same name:\n%s\n\n' "$repo" "$sent"
    return
  fi
  id=$(gh api --paginate "repos/$repo/rulesets?includes_parents=false" --jq ".[] | select(.name == \"$name\") | .id")
  if [ -n "$id" ]; then
    printf '%s' "$sent" | gh api --method PUT "repos/$repo/rulesets/$id" --input - --silent
  else
    printf '%s' "$sent" | gh api --method POST "repos/$repo/rulesets" --input - --silent
  fi
  echo "Set: $name"
}

if [ -z "$dry" ]; then
  seen=$(gh api "repos/$repo" --jq .visibility)
  [ "$seen" = public ] || { echo "$repo is $seen. GitHub has these rules only for public repositories, as long as we don't pay for it. Nothing was changed." >&2; exit 1; }
fi

rule "main: nothing gets lost" <<'RULE'
{
  "name": "main: nothing gets lost",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["refs/heads/main"], "exclude": [] } },
  "bypass_actors": [],
  "rules": [{ "type": "deletion" }, { "type": "non_fast_forward" }]
}
RULE

# 5 is the role "admin" of a repository, and 15368 is GitHub Actions: no other app can say that the checks are green.
rule "main: pull request and green checks" <<'RULE'
{
  "name": "main: pull request and green checks",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["refs/heads/main"], "exclude": [] } },
  "bypass_actors": [{ "actor_type": "RepositoryRole", "actor_id": 5, "bypass_mode": "pull_request" }],
  "rules": [
    {
      "type": "pull_request",
      "parameters": {
        "allowed_merge_methods": ["squash"],
        "required_approving_review_count": 0,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "dismiss_stale_reviews_on_push": true,
        "required_review_thread_resolution": true
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": true,
        "required_status_checks": [
          { "context": "All checks", "integration_id": 15368 },
          { "context": "Your rights and ours", "integration_id": 15368 }
        ]
      }
    }
  ]
}
RULE

if [ -n "$dry" ]; then
  echo "Nothing was sent."
else
  echo "What holds for main now:"
  gh api "repos/$repo/rules/branches/main" --jq '.[] | "  " + .type'
fi
