// SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

package cmd_test

import (
	"go/ast"
	"go/parser"
	"go/token"
	"io/fs"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"testing"
)

// hintRe matches an operator-facing command hint of the form
// `noca <lowercase-word>` or "noca <lowercase-word>" — a backquoted or
// quoted noca followed by a space and a lowercase command word. The fork's
// binary is noca-newt, so any such hint that names the bare upstream
// `noca` would send the operator to the wrong tool on a machine that has
// both installed.
var hintRe = regexp.MustCompile("[`\"']noca [a-z][a-z-]*")

// TestCommandHintsNameNOCANewt scans every non-test Go file under cmd/ and
// internal/ and fails if a string literal contains a `noca <word>` command
// hint. It is the ratchet that keeps the rename from regressing: new
// operator-facing hints must interpolate buildinfo.CLIName (or otherwise
// name noca-newt), never the bare upstream command.
func TestCommandHintsNameNOCANewt(t *testing.T) {
	repoRoot := ".."
	var violations []string

	scan := func(dir string) {
		err := filepath.WalkDir(filepath.Join(repoRoot, dir), func(path string, d fs.DirEntry, err error) error {
			if err != nil {
				return err
			}
			if d.IsDir() {
				return nil
			}
			if !strings.HasSuffix(path, ".go") || strings.HasSuffix(path, "_test.go") {
				return nil
			}
			fset := token.NewFileSet()
			file, err := parser.ParseFile(fset, path, nil, parser.ParseComments)
			if err != nil {
				t.Errorf("parse %s: %v", path, err)
				return nil
			}
			ast.Inspect(file, func(n ast.Node) bool {
				lit, ok := n.(*ast.BasicLit)
				if !ok || lit.Kind != token.STRING {
					return true
				}
				// Strip the surrounding quotes/backticks so the regex sees
				// the literal's content, matching the brief's "string literal
				// contains" wording.
				content := lit.Value
				if m := hintRe.FindString(content); m != "" {
					pos := fset.Position(lit.Pos())
					violations = append(violations,
						strings.TrimSpace(path)+":"+strconv.Itoa(pos.Line)+": "+content)
				}
				return true
			})
			return nil
		})
		if err != nil {
			t.Fatalf("walk %s: %v", dir, err)
		}
	}

	scan("cmd")
	scan("internal")

	if len(violations) > 0 {
		t.Errorf("found %d string literal(s) with a bare `noca <word>` command hint; "+
			"interpolate buildinfo.CLIName (noca-newt) instead:\n  %s",
			len(violations), strings.Join(violations, "\n  "))
	}
}