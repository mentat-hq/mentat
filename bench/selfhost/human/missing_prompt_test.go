package strategy

// Hidden check for hq-b3d2dd. Cases adapted from entireio/cli (MIT, commit f7a135129), with a builder of its own.

import (
	"os"
	"path/filepath"
	"testing"

	"github.com/entireio/cli/cmd/entire/cli/checkpoint/id"

	"github.com/go-git/go-git/v5"
	"github.com/go-git/go-git/v5/plumbing/object"
)

func humanPrompt(t *testing.T, sessions int, files map[string]string) string {
	t.Helper()
	dir := t.TempDir()
	repo, err := git.PlainInit(dir, false)
	if err != nil {
		t.Fatal(err)
	}
	for name, content := range files {
		path := filepath.Join(dir, "a3", "b2c4d5e6f7", name)
		if err := os.MkdirAll(filepath.Dir(path), 0o750); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(content), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	wt, err := repo.Worktree()
	if err != nil {
		t.Fatal(err)
	}
	if _, err := wt.Add("."); err != nil {
		t.Fatal(err)
	}
	hash, err := wt.Commit("tree", &git.CommitOptions{Author: &object.Signature{Name: "Test", Email: "test@test.com"}})
	if err != nil {
		t.Fatal(err)
	}
	commit, err := repo.CommitObject(hash)
	if err != nil {
		t.Fatal(err)
	}
	tree, err := commit.Tree()
	if err != nil {
		t.Fatal(err)
	}
	return ReadLatestSessionPromptFromCommittedTree(tree, id.MustCheckpointID("a3b2c4d5e6f7"), sessions)
}

func TestHuman_PromptOfAnEarlierSession(t *testing.T) {
	meta := `{"session_id":"s"}`
	for name, c := range map[string]struct {
		sessions int
		files    map[string]string
		want     string
	}{
		"latest has none":      {2, map[string]string{"0/prompt.txt": "Real", "1/metadata.json": meta}, "Real"},
		"two latest have none": {3, map[string]string{"0/prompt.txt": "Real", "1/metadata.json": meta, "2/metadata.json": meta}, "Real"},
		"latest is empty":      {2, map[string]string{"0/prompt.txt": "Real", "1/prompt.txt": ""}, "Real"},
	} {
		if got := humanPrompt(t, c.sessions, c.files); got != c.want {
			t.Errorf("%s: got %q, want %q", name, got, c.want)
		}
	}
}

// Passes on the starting code too.
func TestHuman_LatestPromptStillWins(t *testing.T) {
	if got := humanPrompt(t, 2, map[string]string{"0/prompt.txt": "Old", "1/prompt.txt": "New"}); got != "New" {
		t.Errorf("got %q, want the latest session's prompt", got)
	}
	if got := humanPrompt(t, 1, map[string]string{"0/metadata.json": "{}"}); got != "" {
		t.Errorf("got %q, want nothing", got)
	}
}
