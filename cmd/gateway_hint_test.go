// SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

package cmd

import (
	"bytes"
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// TestGatewayStatusNoConfiguredNamesNOCANewt is the regression test for the
// rename bug: with a temp HOME (no gateway manifest), the "no gateway
// configured" hint must name the binary the operator actually has —
// noca-newt — not the upstream noca, which on a machine that also has the
// official noca would run the other tool against the other state directory.
func TestGatewayStatusNoConfiguredNamesNOCANewt(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	t.Setenv("USERPROFILE", home)
	t.Setenv("NOCA_OUTPUT", "text")

	// No gateway manifest exists under the temp HOME, so the select path
	// must take the "not configured" branch.
	manifestPath := filepath.Join(home, ".newt", "noca", "gateway", "manifest.json")
	if _, err := os.Stat(manifestPath); !os.IsNotExist(err) {
		t.Fatalf("expected no gateway manifest at %s, got err=%v", manifestPath, err)
	}

	var out bytes.Buffer
	if err := runGatewaySelect(context.Background(), &out, "noca"); err != nil {
		t.Fatalf("runGatewaySelect() error = %v", err)
	}
	got := out.String()
	if !strings.Contains(got, "No gateway configured.") {
		t.Fatalf("output = %q, want the no-gateway-configured message", got)
	}
	if !strings.Contains(got, "noca-newt gateway start") {
		t.Fatalf("output = %q, want it to name `noca-newt gateway start`", got)
	}
	if strings.Contains(got, "Run `noca gateway start`") {
		t.Fatalf("output = %q, must not tell the operator to run the upstream noca", got)
	}
}