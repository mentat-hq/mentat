package cli

// Hidden check for hq-70c88c, ours. It runs the whole command, as a person would, and accepts the help on either stream,
// with or without an error. The upstream test also wanted the word "Hint:", which the request never mentions.

import (
	"bytes"
	"io"
	"os"
	"strings"
	"testing"
	"time"

	"entire.io/cli/cmd/entire/cli/paths"

	"github.com/go-git/go-git/v5"
	"github.com/go-git/go-git/v5/plumbing/object"
)

func humanEntire(t *testing.T, args ...string) string {
	t.Helper()
	dir := t.TempDir()
	t.Chdir(dir)
	paths.ClearRepoRootCache()
	repo, err := git.PlainInit(dir, false)
	if err != nil {
		t.Fatal(err)
	}
	wt, err := repo.Worktree()
	if err != nil {
		t.Fatal(err)
	}
	who := &object.Signature{Name: "Test", Email: "test@test.com", When: time.Now()}
	if _, err := wt.Commit("start", &git.CommitOptions{Author: who, AllowEmptyCommits: true}); err != nil {
		t.Fatal(err)
	}
	r, w, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	oldOut, oldErr := os.Stdout, os.Stderr
	defer func() { os.Stdout, os.Stderr = oldOut, oldErr }()
	os.Stdout, os.Stderr = w, w // a fix may print there directly
	var buf bytes.Buffer
	cmd := NewRootCmd()
	cmd.SetOut(&buf)
	cmd.SetErr(&buf)
	cmd.SetArgs(args)
	_ = cmd.Execute() // failing with the help shown is fine
	_ = w.Close()
	direct, _ := io.ReadAll(r) // the help is far below what a pipe holds
	return buf.String() + string(direct)
}

func TestHuman_ExplainWithABareWordShowsHelp(t *testing.T) {
	out := humanEntire(t, "explain", "abc123")
	if !strings.Contains(out, "Usage:") || !strings.Contains(out, "--checkpoint") {
		t.Errorf("no help for `entire explain abc123`, got:\n%s", out)
	}
}

// Passes on the starting code too: without a word, the command still does its job.
func TestHuman_PlainExplainStillWorks(t *testing.T) {
	if out := humanEntire(t, "explain", "--no-pager"); strings.Contains(out, "Usage:") || strings.TrimSpace(out) == "" {
		t.Errorf("`entire explain` alone should list checkpoints, got:\n%s", out)
	}
}
