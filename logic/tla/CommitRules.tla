---------------------------- MODULE CommitRules ----------------------------
(* What an update promises: issue 20, DAT-1 to DAT-3. Statements only.       *)
EXTENDS Commit

(* DAT-R1: the version goes up by one exactly when the registered data changes. *)
DAT_R1 == [][\A f \in Files : version'[f] = IF reg'[f] # reg[f] THEN version[f] + 1 ELSE version[f]]_vars

(* DAT-R2: data of a run that is not done is neither in the lake nor in the register. *)
DAT_R2 == \A r \in Runs, f \in Files : run[r] # "done" => live[f] # r /\ reg[f] # r

(* DAT-R3: lake and register agree, but for a committed run whose folder still says what is missing. *)
Unfinished == \E r \in Runs : run[r] = "done" /\ open[r] /\ staged[r] # {}
DAT_R3 == ~Unfinished => live = reg

(* DAT-R3: sooner or later nothing is left behind. *)
DAT_R3_SOON == \A r \in Runs : run[r] = "running" ~> (run[r] \in {"done", "failed"} /\ ~open[r])
=============================================================================
