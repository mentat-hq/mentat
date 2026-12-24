from broker import refuse as r
good = ["pr list --state merged --limit 100 --json number", "pr view 936 --json files --jq .files", "issue view 762 --comments", "run view 5 --log-failed",
 "release view v0.2.797", "api repos/mentat-hq/mentat/pulls/936/files --paginate --jq .[].filename", "api repos/{owner}/{repo}/issues/762/comments",
 "api -X GET repos/mentat-hq/mentat/pulls -f state=closed", "pr view 936 -R mentat-hq/mentat", "search prs --merged x", "pr view https://github.com/mentat-hq/mentat/pull/936", "run view 5 --job 7 --log", "--version"]
bad = ["pr merge 5", "pr close 5", "pr comment 5 --body x", "pr create", "pr edit 5", "pr checkout 5", "issue create", "issue close 5", "issue comment 5", "run rerun 5", "run cancel 5", "run delete 5",
 "run download 5", "release delete v1", "release create v1", "release upload v1 f", "release download v1", "repo delete mentat-hq/mentat", "repo edit", "repo clone x", "repo view other/repo", "workflow run x", "workflow disable x",
 "label create x", "auth token", "auth status", "secret list", "variable set", "alias set x y", "extension install x", "gist create f", "config set a b", "ssh-key list", "cache delete x", "ruleset list", "browse", "codespace list",
 "api graphql -f query=x", "api -X POST repos/mentat-hq/mentat/issues", "api -XPOST repos/mentat-hq/mentat/issues", "api --method=DELETE repos/mentat-hq/mentat", "api repos/mentat-hq/mentat/issues -f title=x",
 "api repos/mentat-hq/mentat/issues --input f", "api repos/other/x", "api user", "api /user/repos", "api repos/mentat-hq/mentat/../../other/x", "api repos/mentat-hq/mentat/%2e%2e/x", "api repos/mentat-hq/mentatx",
 "api repos/mentat-hq/mentat -H X-HTTP-Method-Override:DELETE", "api --hostname evil repos/mentat-hq/mentat", "api -X GET repos/mentat-hq/mentat -F a=@/etc/passwd", "pr list -R other/x", "pr list -Rother/x", "pr list --repo=other/x",
 "pr view https://github.com/other/x/pull/1", "pr view 5 --web", "pr view 5 -w", "search code x --owner other", "search issues repo:other/x", "pr", "foo bar"]
def test():
    for c in good: assert not r(c.split()), c
    for c in bad: assert r(c.split()), c
if __name__ == "__main__":
    test(); print("broker ok:", len(good), "reads allowed,", len(bad), "others refused")
