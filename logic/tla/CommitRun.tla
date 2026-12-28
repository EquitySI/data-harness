----------------------------- MODULE CommitRun -----------------------------
(* Is a recorded run of the real Session a behaviour of the model? Every line *)
(* of the file named by RUN must be one action with the recorded values. The *)
(* gate reads the two messages of Judge: keep their words.                   *)
EXTENDS CommitRules, Sequences, TLC, TLCExt, Json, IOUtils

Run == ndJsonDeserialize(IOEnv.RUN)
VARIABLE line
E == Run[line]
Is(name) == line <= Len(Run) /\ E.event = name
SetOf(list) == {list[n] : n \in 1..Len(list)}

Logged ==
  \/ Is("begin") /\ Begin(E.run)
  \/ Is("journal") /\ Journal(E.run, SetOf(E.files))
  \/ Is("commit") /\ SetOf(E.new) = NewVersion(E.run) /\ Commit(E.run)
  \/ Is("move") /\ Move(E.run, E.file)
  \/ Is("close") /\ Close(E.run)
  \/ Is("fail") /\ Fail(E.run)
  \/ Is("crash") /\ Crash

RunSpec == Init /\ line = 1 /\ [][Logged /\ line' = line + 1]_<<vars, line>>

Judge ==
  LET taken == TLCGet("stats").diameter - 1 IN
  IF taken = Len(Run) THEN PrintT("RUN ACCEPTED, events " \o ToString(taken))
  ELSE PrintT("RUN REFUSED at event " \o ToString(taken + 1) \o ": " \o ToString(Run[taken + 1]))
=============================================================================
