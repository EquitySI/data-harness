------------------------------- MODULE Commit -------------------------------
(* The model of src/dth/commit.py: one update at a time stages its files,     *)
(* writes a journal, commits in the register, then moves the files. One       *)
(* action is one call through a port, so the process can die between any two. *)
(* The content of a file is the number of the run that wrote it (0: before).  *)
EXTENDS Naturals

CONSTANTS
  Files, Runs,
  MaxCrash,     \* how often a process may die
  (* The protections. TRUE is the code; the gate switches each one off to see that a rule needs it. *)
  OnlyNew,      \* versions.after: only a file with other data gets a new version
  CommitFirst,  \* Session.commit: the register first, then the moves
  Finish        \* Session.settle: the moves of a committed run are finished, not dropped

VARIABLES
  live,         \* file -> what the lake holds
  reg,          \* file -> what the register says it holds
  version,      \* file -> its version
  run,          \* run -> none, running, done, failed
  open,         \* run -> its folder is there
  writes,       \* run -> the files in its journal ({}: it has no journal)
  staged,       \* run -> those of them that were not moved yet
  alive,        \* the process of the latest run lives
  crashes

vars == <<live, reg, version, run, open, writes, staged, alive, crashes>>

Init ==
  /\ live = [f \in Files |-> 0]
  /\ reg = [f \in Files |-> 0]
  /\ version = [f \in Files |-> 1]
  /\ run = [r \in Runs |-> "none"]
  /\ open = [r \in Runs |-> FALSE]
  /\ writes = [r \in Runs |-> {}]
  /\ staged = [r \in Runs |-> {}]
  /\ alive = FALSE
  /\ crashes = 0

(* Session.begin, after Session.settle: nothing of an earlier run is left. *)
Begin(r) ==
  /\ run[r] = "none"
  /\ \A q \in Runs : q < r => run[q] \in {"done", "failed"}
  /\ \A q \in Runs : ~open[q]
  /\ run' = [run EXCEPT ![r] = "running"]
  /\ open' = [open EXCEPT ![r] = TRUE]
  /\ alive' = TRUE
  /\ UNCHANGED <<live, reg, version, writes, staged, crashes>>

(* LakeFiles.write_journal; W are the files that hold other data than the lake. *)
Journal(r, W) ==
  /\ alive /\ run[r] = "running" /\ open[r] /\ writes[r] = {} /\ W # {}
  /\ writes' = [writes EXCEPT ![r] = W]
  /\ staged' = [staged EXCEPT ![r] = W]
  /\ UNCHANGED <<live, reg, version, run, open, alive, crashes>>

NewVersion(r) == IF OnlyNew THEN writes[r] ELSE Files

(* SqlRegister.finish: one transaction. *)
Commit(r) ==
  /\ alive /\ run[r] = "running" /\ open[r]
  /\ run' = [run EXCEPT ![r] = "done"]
  /\ reg' = [f \in Files |-> IF f \in writes[r] THEN r ELSE reg[f]]
  /\ version' = [f \in Files |-> IF f \in NewVersion(r) THEN version[f] + 1 ELSE version[f]]
  /\ UNCHANGED <<live, open, writes, staged, alive, crashes>>

(* LakeFiles.move, by the run itself or by the next process. A file that was moved before stays. *)
Move(r, f) ==
  /\ open[r] /\ f \in writes[r]
  /\ run[r] = "done" \/ (~CommitFirst /\ run[r] = "running")
  /\ live' = IF f \in staged[r] THEN [live EXCEPT ![f] = r] ELSE live
  /\ staged' = [staged EXCEPT ![r] = @ \ {f}]
  /\ UNCHANGED <<reg, version, run, open, writes, alive, crashes>>

(* LakeFiles.close: at the end, or when a run is given up. *)
Close(r) ==
  /\ open[r]
  /\ run[r] = "done" => (staged[r] = {} \/ (~Finish /\ ~alive))
  /\ open' = [open EXCEPT ![r] = FALSE]
  /\ writes' = [writes EXCEPT ![r] = {}]
  /\ staged' = [staged EXCEPT ![r] = {}]
  /\ alive' = (alive /\ run[r] = "running")
  /\ UNCHANGED <<live, reg, version, run, crashes>>

(* SqlRegister.fail: after the folder is gone. *)
Fail(r) ==
  /\ run[r] = "running" /\ ~open[r]
  /\ run' = [run EXCEPT ![r] = "failed"]
  /\ alive' = FALSE
  /\ UNCHANGED <<live, reg, version, open, writes, staged, crashes>>

Crash ==
  /\ alive /\ crashes < MaxCrash
  /\ alive' = FALSE
  /\ crashes' = crashes + 1
  /\ UNCHANGED <<live, reg, version, run, open, writes, staged>>

Next ==
  \/ \E r \in Runs : Begin(r) \/ Commit(r) \/ Close(r) \/ Fail(r)
  \/ \E r \in Runs, W \in SUBSET Files : Journal(r, W)
  \/ \E r \in Runs, f \in Files : Move(r, f)
  \/ Crash

(* What must happen sooner or later: a process works on, or the next one settles. *)
Fair == \A r \in Runs :
  /\ WF_vars(Close(r)) /\ WF_vars(Fail(r))
  /\ \A f \in Files : WF_vars(Move(r, f))

Spec == Init /\ [][Next]_vars /\ Fair
=============================================================================
