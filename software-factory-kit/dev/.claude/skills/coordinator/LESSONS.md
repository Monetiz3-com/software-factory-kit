# Coordinator: lessons and what they cost

A part of the skill `coordinator`. It is read when the skill says so, not at every start of a chat.

## Lessons and cost

After every three closed tasks, and whenever work is sent back: read the reflections in `team.py show coordinator`. A sentence is read once; what the tool asks is met every time. So take the strongest form that fits:

| Form | Command |
|---|---|
| A question every card of one kind answers | `team.py lesson coordinator --as probe --trait <trait> --text "<the question>" [--replaces <id>]` (`team.py settings` prints the traits; each holds at most six questions) |
| A duty of the depth table that catches it | `team.py lesson coordinator --as gate --thing <duty> --text "..."` |
| A setting you made for it | `team.py lesson coordinator --as setting --thing <key> --text "..."` |
| A test or a script | the command below, with its path in `--check` |
| A sentence, when no machine can see it | the command below, with `--check "none: <why>"` |

`--class <trait or duty>` says what a lesson is about, and `--instead-of L<n>` names the rule it replaces. When the class of a sentence is proposed again, `OWED upgrade` says that the sentence did not hold.

For a test or a sentence: `team.py lesson coordinator --task NN --text "<what happened -> rule from now on>" --check <path of the script or test that now enforces it> --scope kind:code`. Where no machine can check it: `--check "none: <why a machine cannot check it>"`. The scope is the narrowest one that is true: `component:<name>`, `kind:code`, `kind:documents`, `depth:<light, standard or deep>`, or `all`, which needs `--cost "<minutes per task>"`. Compare the turns in `team.py metrics` with each card's budget; adjust budgets, models or task size, and record the decision.

A rule costs every task it holds for, so it has a scope and the rules have a limit (`rules_max`). A proposal that says again what a rule says, or that is not worth its cost, is refused with the reason: `team.py lesson coordinator --refuse --text "..." --reason "..."`. A rule that no longer earns its cost is retired: `team.py lesson coordinator --retire L<n> --reason "..."`. A rule keeps its number. `--scope role:builder` makes it a rule for one kind of role. Every assign carries the ids of the rules in force for its receiver and its task, and the receiver's brief prints their text: do not copy rules into an assign.
