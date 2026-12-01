# Working rules for AI coding agents (any tool)

Project: llama2.c Stories260K (next: Stories15M) on a CV32E40P (RV32IMFC + FPU) core with GEMV and VFU accelerators, target ZCU104 (XCZU7EV), results bit-exact between software and hardware.
This file only holds rules and pointers. The state of the work is in the repository.

## Start here
1. Read `docs/HANDOFF_NEXT_SESSION.md` (current state, what is open, what needs the owner's permission, pitfalls). Then `docs/DDR_ARCH_PLAN.md`, `docs/VERIFICATION_PLAN.md`, `docs/EXPERIMENT_LOG.md`, `docs/LESSONS_LEARNED.md`, `docs/REPRODUCE_CHECKS.md`.
2. Do not trust memory or an earlier conversation about the state of the code or the tests. Check `git log`, `git status` and run the relevant test.
3. Regression: `./reproduce.sh quick` must print `50/50 OK` (about 29 minutes on the author's PC; run it in the background with a log).

## How to report (the owner reads Korean; answer in Korean)
- Conclusion and recommendation first, then the reasons. For an important judgement give the main risk and the condition under which the recommendation would be reversed.
- Keep fact, estimate, assumption and "not verified" apart. "The code should work" and "I ran it and it worked" are different statements; never mix them.
- Report finished / unfinished / not verified separately. Do not report something unverified as done.
- Ask only when the answer changes what you do. Otherwise state the assumption and go on. If new evidence overturns a decision the owner made, report it at once.
- Basic digital design and RTL concepts need no explanation; explain only what is new.

## Permissions (ask first, do not assume approval carries over)
- Never push to `main`. Work on a new branch, open a PR; the owner merges. Never merge a PR yourself.
- Force push, deleting a remote branch or a worktree, and anything that publishes content outside the repository need the owner's explicit yes. The repository is public: no personal data, no email addresses, no home paths in commits or PR text.
- Downloading code or data needs approval (say what and how large). Work and downloads go into a separate empty directory, never into the repository.
- Anything listed under "permission needed" in `docs/HANDOFF_NEXT_SESSION.md` stays untouched until the owner says so (for example starting P5 on a new branch).
- Writing to Notion or another record happens only after the owner approves. Notion holds decisions and lessons, GitHub holds code and measured results.

## Git hygiene
- Add files by name. Never `git add <directory>` or `git add -A`: generated results once put 1.16 GB into a commit. Check `git diff --cached --stat` before each commit.
- Never commit `stories15M.bin`, `stories260K.bin` copies, dumps, `m15/results*`, `repro/`, `.scratch/`, `obj*/` or Vivado outputs.
- Scratch and logs go to `.scratch/` or the session scratch directory.

## Processes and long jobs
- Never use `pkill -f <name>` or `ps | grep <name>` to find a PID: the command line matches itself and kills the shell. Keep PIDs in files.
- A script that watches a long run deletes the previous output file at the start of every attempt (stale files caused false results).
- Run long jobs in the background with a time-stamped log. Check that the PC does not go to sleep before a long synthesis, and run only one Vivado synthesis at a time (about 13 GB of host memory).

## Verification practice (this project's rules)
- Bit-exact between software and hardware is the criterion; the int8 weight criterion is nll_delta <= 0.01 and argmax agreement >= 0.97 (decision D1).
- A new test must be shown to detect a fault: build a mutation (change an instruction, an address, a flag, an expected value) and see it fail. A test that passed on the first try is not yet a proof.
- Values that differ per model (merged constants such as `OPTA_K`, the hard-coded config tuple, absolute addresses, table sizes) are listed and checked before a new model is used (lesson R15).
- Record every new result in the same commit as the test: a row in `docs/gen_verification_plan.py`, an entry in `docs/experiments/experiment_log_data.py`, the raw output via `docs/experiments/archive_raw.py`, then regenerate `docs/VERIFICATION_PLAN.md` and `.xlsx` (needs `openpyxl`, use a virtual environment) and `docs/EXPERIMENT_LOG.md`.
- Hardware changes: the 120 MHz timing margin (WNS +0.44 ns on the DDR top) and the debug module must stay. Do not add FPGA-only primitives (BUFG, BSCANE2, and similar): the FPGA is the stage before an ASIC.
