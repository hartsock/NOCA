// SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
// SPDX-License-Identifier: Apache-2.0

package buildinfo

// CLIName is the operator-facing command name for this fork's binary.
// Every hint, error, or help string that tells the operator to run a
// subcommand must name this binary, not the upstream `noca`.
const CLIName = "noca-newt"

// These values are injected at build time.
var (
	Version = "dev"
	Commit  = "none"
	Date    = "unknown"
)
