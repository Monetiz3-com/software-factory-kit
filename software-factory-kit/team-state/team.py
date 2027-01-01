#!/usr/bin/env python3
"""Team state tool. Every agent uses it to read and write the shared team state.

All state is structured records (JSON), never free text files: status, task cards, acceptance lists,
messages, acknowledgements, reflections, journal events, lessons, decisions.
Run `team.py --help` for the commands. `sync.sh` checks, saves and shares what you wrote.
"""
import argparse
import os
import sys
import traceback

from team_core import HUB, KEPT, RESULTS, STATUSES, STEPS, TYPES, UNDO, LAST, Refused, emit
from team_undo import Printed
from team_bulk import cmd_cards, cmd_requirement
from team_cards import cmd_card, cmd_criterion, cmd_start, cmd_verify
from team_lists import cmd_list
from team_doctor import cmd_doctor
from team_arch import cmd_arch, cmd_component, cmd_flow, cmd_vision
from team_flow import dry_run
from team_chart import cmd_moves
from team_ahead import cmd_lacks
from team_proof import cmd_baseline
from team_earlier import cmd_earlier
from team_design import cmd_design, cmd_design_read
import team_probes  # noqa: F401  (it registers its group of settings)
import team_ci  # noqa: F401  (it knows the runs on the CI machine)
from team_define import KINDS as WHAT_IT_DOES, cmd_definition
from team_exam import cmd_exam
from team_sure import cmd_expect
import team_weight  # noqa: F401  (it says how much proof a point gets)
import team_early  # noqa: F401  (it joins and drafts while a card is reviewed)
import team_carry  # noqa: F401  (it compares joined work with what was reported)
import team_joined  # noqa: F401  (it knows what a decision keeps off the development branch)
from team_prove import cmd_prove
from team_roles import KIND_NAMES, arguments, cmd_model, cmd_preflight, cmd_role, cmd_role_kind, stored_role
from team_inbox import cmd_ack, cmd_note, cmd_clear, cmd_decide, cmd_inbox, cmd_lesson, cmd_reflect, cmd_status
from team_route import cmd_route
from team_sched import cmd_schedule
from team_agent import cmd_agent_state
from team_loop import cmd_cycle
from team_ready import cmd_ready
from team_meter import cmd_usage
from team_release import cmd_release
from team_deadline import cmd_deadline
from team_repeat import cmd_again
import team_except  # noqa: F401  (it closes what needs no decision of the owner)
from team_impact import cmd_impact
from team_input import cmd_input
from team_bug import cmd_cause
from team_known import cmd_known
from team_proven import cmd_proven
from team_trouble import cmd_trouble
from team_author import cmd_heard
from team_help import cmd_part
from team_interface import cmd_interface, cmd_interface_read
from team_awake import cmd_after_join, cmd_turn
from team_runway import cmd_runway
from team_due import cmd_due
from team_still import cmd_still
from team_gate import cmd_approval, cmd_landed, cmd_plain
from team_qa import cmd_qa
from team_intake import cmd_project, cmd_read
from team_settings import cmd_setting
from team_owner import cmd_only, cmd_owner, cmd_pause
from team_plan import cmd_next
from team_docs import cmd_doc
from team_rules import check
from team_board import build_board
from team_view import KINDS, cmd_code, cmd_history, cmd_metrics, cmd_plan, cmd_search, cmd_show, cmd_takeover
from team_brief import cmd_brief
from team_send import cmd_connect, cmd_finish, cmd_send


def cmd_board(a):
    build_board()


def cmd_check(a):
    KEPT.on = False   # what goes to the others is read from its own file
    from team_sched import settle
    settle(a.role, validate_cards=True)   # a start that the state as it is now does not allow is taken back before anything is shared
    return check(a.role)


HUB_ONLY = {"cmd_lesson": "A lesson (a rule, a refused proposal, a retired rule)", "cmd_decide": "A decision", "cmd_clear": "That an agent was answered",
            "cmd_role": "A role of the team"}   # commands that write the coordinator's own files
ON_COMPUTER = ("cmd_heard", "cmd_turn", "cmd_fetch", "cmd_run_bg", "cmd_programs", "cmd_copy", "cmd_copies", "cmd_publish")   # what they do is no record, so there is nothing to try in a copy of the state
READ_ONLY = ("cmd_show", "cmd_lacks", "cmd_brief", "cmd_inbox", "cmd_due", "cmd_still", "cmd_runway", "cmd_doctor", "cmd_agent_state", "cmd_role_kind", "cmd_preflight")


def parser():
    p = argparse.ArgumentParser(description="Team state tool. Add --dry-run to any command: every check runs, nothing is written.")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, fn, *args, role=True):
        s = sub.add_parser(name, help=fn.__doc__ or name)
        s.set_defaults(fn=fn, verb=name)   # `command` is also an option of some of them
        if role:
            s.add_argument("role")
        for arg in args:
            flags, kw = (arg, {}) if isinstance(arg, str) else arg
            s.add_argument(*(flags if isinstance(flags, tuple) else (flags,)), **kw)
        return s
    add("status", cmd_status, "--task", "--step", "--doing", "--next", "--blocked", "--needs-coordinator", "--notes", "--model")
    add("card", cmd_card, "task", "--title", ("--status", {"choices": STATUSES}), ("--step", {"choices": STEPS}),
        "--held-by", "--reviewer", "--lane", "--issue", "--pr", "--branch", "--next", "--blocked", "--goal", ("--reach", {"help": "how a user reaches what this task builds: the command, page or call; or: not yet: <the open task that will connect it>"}),
        ("--budget-turns", {"type": int}), "--needs", ("--needs-why", {"action": "append", "metavar": "NN=WHY", "help": "why this card needs task NN: the file, contract or symbol; once for each need"}), ("--need-add", {"action": "append", "metavar": "NN=USED", "help": "one more need, with the file or name that is used"}),
        ("--need-drop", {"action": "append", "metavar": "NN", "help": "take one need off, with --reason"}), ("--replace-needs", {"action": "store_true", "help": "--needs is the whole new list, and what it leaves out goes"}),
        ("--bug", {"help": "what was seen wrong: this task repairs it, and its report stands on a test that was red there; none: it is no repair"}), "--holds", ("--share-after", {"action": "append", "nargs": 3, "metavar": ("TASK", "FILE", "CHANGE")}), ("--adds", {"help": "files to which this card only adds lines: other cards that only add to them run beside it"}), "--requirements", "--components", "--provides", "--uses", "--person-step", "--size",
        ("--kind", {"choices": ["code", "documents"]}), ("--depth", {"choices": ["light", "standard", "deep"]}),
        ("--passes-after", {"help": "tasks that must be Done before this one is CLOSED; it may start before them (an agreed interface is enough)"}),
        ("--needs-interface", {"help": "tasks whose published interface is enough to begin; this one is reported after they are reported and closed after they are Done"}),
        ("--decision", {"help": "the recorded decision that names this task, D<n>: with --status Cancelled, or with a start over the limit of started tasks"}),
        ("--after", {"help": "order only: tasks this one comes after in the plan. It does not wait for them; a need (--needs) does"}),
        ("--urgent", {"help": "why this card goes before every other one, at each role it reaches; none: it is urgent no more"}),
        ("--reason", {"help": "why a card that is begun goes to another role; both roles get a record"}),
        ("--owner-said", {"help": "the owner's words for a change of step outside the table of moves; recorded and shown on the dashboard"}))
    add("start", cmd_start, "task")
    add("next", cmd_next, ("--all", {"action": "store_true"}), role=False)
    add("cycle", cmd_cycle, ("--strict", {"action": "store_true"}), ("--quiet", {"action": "store_true"}), role=False)
    add("doc", cmd_doc, "task", "--root", ("--file", {"required": True}), ("--state", {"required": True, "choices": ["updated", "no-change"]}),
        "--commit", "--reason")
    add("requirement", cmd_requirement, "--id", "--text", ("--from", {"dest": "source"}))
    add("cards", cmd_cards, ("--from", {"dest": "source", "required": True}), ("--replace-needs", {"action": "store_true", "help": "the needs of the file are the whole new lists, and what they leave out goes"}))
    add("model", cmd_model, ("--seen", {"required": True}))
    add("doctor", cmd_doctor, ("role", {"nargs": "?"}), "--code", role=False)
    add("preflight", cmd_preflight, ("--policy", {"action": "store_true", "help": "print the installed kit branch-policy manifest as JSON"}), ("--host-check", {"action": "store_true", "help": "inspect this session’s repository access and effective hosted rules"}), ("--done", {"action": "store_true", "help": "every command was run once while a person sat there"}),
        ("--refused", {"action": "append", "default": [], "help": "a command the product did not allow"}))
    add("role", cmd_role, ("role", {"nargs": "?", "metavar": "writer", "help": "the role that writes the record; from 3.3 it must be given"}), ("--name", {"required": True}), ("--model", {"required": True}), "--lane",
        ("--effort", {"choices": ["low", "medium", "high", "xhigh"]}),
        ("--kind", {"choices": KIND_NAMES}), role=False)
    add("role-kind", cmd_role_kind, ("role", {"nargs": "?"}), "--name", role=False)
    add("after-join", cmd_after_join, ("--ended", {"action": "store_true"}), ("--nothing-due", {"action": "store_true"}))
    add("agent-state", cmd_agent_state, ("role", {"nargs": "?"}), "--name", role=False)
    border = (("--permit", {"metavar": "ID", "help": "this work stands on a permission of the owner: the id of its question"}), ("--overstepped", {"help": "more was done than that permission allows: what"}),
              ("--strike", {"metavar": "ID", "help": "the proof or the run made with it; it counts for nothing"}))
    verdict = (("--defects", {"type": int}), "--severe", (("--followup", "--follow-up"), {"action": "append", "dest": "followup"}), "--fixed", "--faults", "--survivors",
               ("--defect", {"action": "append", "help": "one defect of a NOT PASS with its class: \"<acceptance|data|safety|users|input>: <text>\""}),
               ("--gone", {"action": "append", "help": "a test that the work took away: \"<test, file or folder>=replaced by <test>\" or \"...=taken away because <why>\"; once for each"}),
               ("--probe", {"action": "append", "help": "the answer to one question of the card's traits: \"<id>=<what you tried, and what happened>\" or \"<id>=not here: <why>\"; once for each"}),
               ("--attacked", {"help": "what was attacked before the hand-over"}), ("--not-attacked", {"help": "what was not attacked"}),
               ("--own-test", {"action": "append", "help": "with a PASS: a missing test the reviewer wrote on the builder's branch, \"<test>=<the rule it was seen to fail without>\"; once for each"}),
               ("--open-question", {"action": "append", "help": "in a report: one question that changes no expected value, with its place and your recommendation; numbered 1..n"}),
               ("--settled", {"help": "at step 4: one decision for each numbered question of the report, \"1=<decision>,2=...\""}))
    add("reflect", cmd_reflect, ("--task", {"required": True}), ("--step", {"required": True, "choices": STEPS}),
        ("--well", {"required": True}), ("--wrong", {"required": True}), ("--weakest", {"required": True}), "--lesson", ("--lesson-class", {"dest": "class_", "help": "what the lesson is about: a trait or a duty of the depth table"}), "--failed", "--unverified")
    add("finish", cmd_finish, ("--task", {"required": True}), ("--result", {"required": True, "choices": RESULTS}),
        ("--subject", {"required": True}), ("--ref", {"action": "append", "default": []}), ("--well", {"required": True}),
        ("--wrong", {"default": "nothing"}), ("--weakest", {"default": "nothing"}), ("--cause", {"help": "of a repair: why the fault came, not where it showed"}), ("--sure", {"choices": ["certain", "likely", "unsure", "unknown"], "help": "how sure you are; it proves nothing, the tool compares it with the verdict"}), ("--facts", {"help": "what your answer stands on: points, commits, files, records"}), ("--not-seen", {"help": "what you could not look at"}), ("--would-change", {"help": "the one fact that would change your mind"}), ("--happened", {"help": "as expected, or what was different and why"}), "--lesson", ("--lesson-class", {"dest": "class_", "help": "what the lesson is about: a trait or a duty of the depth table"}), "--failed", "--unverified", "--body", "--body-file", *verdict, *border)
    add("vision", cmd_vision, ("--text", {"required": True}))
    add("component", cmd_component, ("--name", {"required": True}), ("--purpose", {"required": True}),
        ("--paths", {"required": True}), "--pattern", "--uses")
    add("flow", cmd_flow, ("--name", {"required": True}), ("--steps", {"required": True}), "--about")
    add("arch", cmd_arch, ("--root", {"default": "."}), "--task", "--commit")
    add("code", cmd_code, "word", ("--root", {"default": "."}), ("--limit", {"type": int, "default": 30}), role=False)
    add("approval", cmd_approval, "task", ("--pr", {"required": True}), ("--author", {"required": True}),
        ("--approver", {"required": True}), ("--commit", {"required": True}), "--verify")
    add("plain", cmd_plain, "file", role=False)
    add("runway", cmd_runway, role=False)
    add("ready", cmd_ready, ("--topic", {"help": "one row of the list; without it the whole list is shown"}), ("--field", {"action": "append", "default": [], "metavar": "NAME=VALUE", "help": "one field of the answer; may be given many times"}),
        ("--name", {"help": "which one, for a topic with many entries"}), ("--not-needed", {"metavar": "WHY", "help": "why this project does without it"}), ("--owner-said", {"help": "the owner's words"}))
    add("usage", cmd_usage, ("--read", {"metavar": "ROLE"}), role=False)
    add("interface", cmd_interface, "task", ("--commit", {"required": True}), ("--files", {"required": True, "help": "the files that hold names, types, tables and test doubles: <path>,<path>"}))
    add("interface-read", cmd_interface_read, "task", ("--result", {"required": True, "choices": ["pass", "gaps"]}), ("--text", {"required": True}))
    add("part", cmd_part, "task", ("--done", {"help": "what is done"}), ("--left", {"help": "what is left"}), ("--give", {"help": "the part that another pair of hands can take"}), ("--files", {"help": "the files of that part alone: <path>,<path>"}),
        ("--nothing", {"metavar": "WHY", "help": "why no part can be given away"}), ("--commit", {"help": "where the part begins; or, from who took it, the commit that holds it"}), ("--found", {"help": "of a review: what was looked at and found"}), ("--take-back", {"metavar": "WHY"}))
    add("definition", cmd_definition, ("role", {"nargs": "?"}), ("--json", {"action": "store_true"}), role=False)
    add("expect", cmd_expect, "task", ("--text", {"required": True, "help": "what will come out, and how it is seen"}))
    add("exam", cmd_exam, ("--answer", {"action": "append", "default": [], "metavar": "K1=<letter>"}), ("--add", {"help": "a question of the project"}), ("--options", {"help": "a=<...>;b=<...>"}), ("--right", {"help": "the letter of the right answer"}), ("--for", {"dest": "kinds", "help": "the kinds of role that are asked"}))
    add("heard", cmd_heard)
    add("release", cmd_release, ("name", {"nargs": "?"}), ("--targets", {"help": "what must work: tasks or requirements, as the owner named them"}), ("--owner-said", {"help": "the owner's words"}))
    add("deadline", cmd_deadline, ("--release", {"help": "the release (team.py release); not given: the newest one"}), ("--by", {"help": "the time in UTC, YYYY-MM-DD HH:MM"}), ("--owner-said", {"help": "the owner's words"}))
    add("again", cmd_again, ("--free", {"metavar": "ROLE", "help": "the coordinator lets a held role start again on the same duties"}), "--reason")
    add("impact", cmd_impact, ("ref", {"nargs": "?", "help": "a requirement"}), "--task", ("--holds", {"metavar": "WHY", "help": "the task stays as it is"}), ("--changed", {"metavar": "WHAT", "help": "its list was changed: what it says now"}))
    add("input", cmd_input, ("id", {"nargs": "?"}), ("--file", {"help": "a text from outside"}), ("--source", {"help": "where it comes from"}), ("--next-version", {"action": "store_true", "help": "a newer text of the same source: only what is new in it"}),
        ("--point", {"help": "the number of a point"}), ("--as", {"dest": "taken", "choices": ["applied", "asked", "declined"]}), ("--where", {"dest": "place", "help": "the record that holds the point now, or why it is declined"}))
    add("known", cmd_known, ("role", {"nargs": "?"}), ("words", {"nargs": "*"}), "--question", "--answer", ("--to", {"metavar": "ID", "help": "with --answer: the question it answers"}), ("--read", {"metavar": "ID", "help": "you read the answer to your question"}), ("--wrong", {"metavar": "ID", "help": "with --question: the answer that turned out wrong"}), ("--sources", {"help": "the files of the code it stands on: <path>,<path>"}), ("--sure", {"choices": ["certain", "likely", "unsure"]}), "--commit", role=False)
    add("cause", cmd_cause, "task", ("--seen-on", {"metavar": "COMMIT", "help": "where it is wrong"}), ("--commit", {"help": "the same with a test that fails"}), ("--text", {"help": "why it comes"}), ("--sources", {"help": "the files it stands on"}), ("--sure", {"choices": ["certain", "likely", "unsure"]}),
        ("--not-seen", {"metavar": "TRIED", "help": "it could not be seen: what you tried and what is missing"}), ("--root", {"help": "the code folder"}), ("words", {"nargs": "*", "metavar": "-- <test command>"}))
    add("proven", cmd_proven, role=False)
    add("trouble", cmd_trouble, ("--settled", {"metavar": "NUMBER", "help": "something was changed about this one"}), "--reason")
    add("due", cmd_due)
    add("still", cmd_still, role=False)
    add("owner", cmd_owner, "--ask", "--task", "--options", "--recommend", "--default", "--waiting", "--answer", "--text", ("--delegate-to", {"help": "with an owner answer, record the registered role chosen to carry it out"}),
        ("--holds", {"choices": ["none", "task", "roles", "all"], "help": "what the question holds until its answer; not given: its task, else the roles of --waiting, if it names one"}),
        ("--permit", {"help": "the question asks for a permission: the action"}), ("--for", {"dest": "what", "help": "what exactly the permission is for"}), ("--until", {"help": "when it ends: YYYY-MM-DD HH:MM, in UTC"}),
        ("--about", {"choices": ["money", "main"], "help": "the question is about money or the main branch: only words that the owner typed answer it"}),
        ("--given", {"choices": ["yes", "no"], "help": "with --answer: whether the owner gave the permission"}), ("--withdraw", {"metavar": "ID", "help": "the owner takes a permission back; --text holds the owner's words"}),
        ("--object-by", {"metavar": "TIME", "help": "with --ask: the default is taken at this time unless the owner objects, a day from now or later (UTC); never for money, a permission or the main branch"}), ("--group", {"help": "with --ask: the proposal this question is a part of"}),
        ("--covered-by", {"metavar": "ID", "help": "with --answer: the decision D<n> or the answered question that settles it already"}), ("--answer-group", {"metavar": "NAME", "help": "one word of the owner for a whole proposal; --text holds it"}),
        ("--verdict", {"choices": ["approve", "changes", "return"]}), ("--but", {"action": "append", "metavar": "ID=ANSWER", "help": "with changes: a question that is answered in another way than recommended"}),
        ("--default-stands", {"metavar": "ID", "help": "close a question that holds nothing, after a day: its default stands"}))
    add("only", cmd_only, ("--tasks", {"help": "the tasks of the limit, for example 01,02; what they need may start too"}),
        ("--lift", {"action": "store_true", "help": "lift the limit: every ready task may start again"}),
        ("--owner-said", {"help": "the owner's words; every role reads them in its brief"}))
    add("pause", cmd_pause, ("--owner-said", {"help": "the owner's words, or the id of the question the owner answered with them"}), ("--reason", {"help": "with --roles: the coordinator's own order, and why"}), ("--roles", {"help": "only these roles rest: <role>,<role>"}),
        ("--until", {"help": "the pause ends by itself: YYYY-MM-DD HH:MM, in UTC"}))
    add("resume", cmd_pause, "--owner-said", ("--reason", {"help": "why the coordinator ends a rest that it ordered itself"}), ("--roles", {"help": "only these roles go on"}), ("--until", {"help": argparse.SUPPRESS}))
    add("project", cmd_project, ("--readiness", {"action": "store_true", "help": "show intake, plan approval and missing planning records"}), "--name", "--goal", "--done-when", "--understanding", "--agreed", "--plan-agreed", "--details", ("--host", {"choices": ["local", "github", "gitlab", "other"]}),
        "--builders", "--reviewers")
    add("read", cmd_read)
    add("connect", cmd_connect, ("--name", {"required": True}), ("--kind", {"required": True}), ("--where", {"required": True}),
        ("--scope", {"required": True}), "--owner-said", ("--to", {"default": "infra"}))
    add("landed", cmd_landed, ("task", {"nargs": "?"}), "--branch", "--pr", "--commit", ("--seen", {"help": "the coordinator: the tip of the main branch, as its brief names it, was read"}), ("--from-git", {"action": "store_true", "help": "asked by the save of the merge role: writes the records of tasks that the main branch holds already"}),
        "--owner-said", ("--head", {"help": "the head of the change that was merged, when --commit is the merge itself"}),
        ("--root", {"help": "the code folder: the tool then compares the merged head with the verdict's commit"}), ("--base", {"help": "the commit it was merged into"}),
        ("--for", {"dest": "what", "choices": ["code", "documents"], "default": "code", "help": "documents: the merge of the documents of a closed task"}))
    add("moves", cmd_moves, ("--doc", {"action": "store_true", "help": "the whole flow as one document (FLOW.md)"}), role=False)
    add("schedule", cmd_schedule)
    add("route", cmd_route, ("task", {"nargs": "?"}), ("--all", {"action": "store_true", "help": "every card that waits for its standard move; what needs a decision is printed as LEFT with its command"}),
        ("--even", {"action": "store_true", "help": "work that nobody began goes from a role that holds two or more such cards to one of its kind that has none"}))
    add("qa", cmd_qa, ("--commit", {"required": True}), ("--result", {"required": True, "choices": ["pass", "fail"]}),
        ("--ran", {"required": True}), "--not-run", "--defects")
    add("setting", cmd_setting, ("role", {"nargs": "?"}), "--key", "--value", "--owner-said", ("--get", {"help": "print one setting; any role"}), role=False)
    add("metrics", cmd_metrics, role=False)
    from team_pace import cmd_pace
    add("pace", cmd_pace, role=False)
    add("takeover", cmd_takeover)
    add("note", cmd_note, ("--task", {"default": "none", "help": "omit for a project planning note"}), ("--kind", {"choices": ["question", "proposal", "risk", "assumption", "milestone", "first-use", "full-release", "estimate", "actual-cost", "shared-allowance", "subscription", "operating-cost", "architecture", "environment", "design-review"]}), ("--text", {"required": True}),
        ("--ref", {"action": "append", "default": []}))
    add("send", cmd_send, ("--to", {"required": True}), ("--type", {"required": True, "choices": TYPES}),
        ("--task", {"default": "none"}), ("--subject", {"required": True}), "--body", "--step", "--need", "--tried",
        ("--person", {"help": "on a blocker: the one thing a person has to press or to answer in this chat"}),
        ("--result", {"choices": RESULTS}), "--reply-to", ("--ref", {"action": "append", "default": []}), *verdict, *border)
    add("criterion", cmd_criterion, "task", ("--id", {"required": True}), "--text", ("--moved-to", {"help": "the task where this point is checked from now on; one command writes both lists"}), "--check", "--expect",
        "--fault", ("--level", {"choices": ["fixture", "integration", "real", "person"]}), ("--amend", {"action": "store_true"}), "--reason",
        ("--hard", {"choices": ["data", "safety", "users"]}))
    add("verify", cmd_verify, "task", ("--id", {"required": True}), ("--passes", {"required": True, "choices": ["yes", "no"]}),
        ("--evidence", {"required": True}), ("--commit", {"required": True}))
    add("inbox", cmd_inbox)
    add("ack", cmd_ack, ("id", {"nargs": "?"}), ("--before", {"metavar": "YYYY-MM-DD", "help": "every open message of before that day at once; a question without an answer and the assign of a task you hold stay"}))
    add("show", cmd_show)
    add("brief", cmd_brief, ("--rules", {"action": "store_true", "help": "every rule in force for the work of this role, and nothing else"}))
    add("check", cmd_check, ("--joined", {"action": "store_true"}))
    add("lacks", cmd_lacks, "task")
    add("baseline", cmd_baseline)
    add("earlier", cmd_earlier, ("--merged", {"help": "tasks finished before the upgrade that the main branch holds: <task>,<task> or all"}), ("--answered", {"help": "questions from before the upgrade that need no answer any more: <id>,<id> or all"}), "--reason")
    add("clear", cmd_clear, ("role", {"nargs": "?", "metavar": "writer", "help": "the role that writes the record; from 3.3 it must be given"}), "agent", role=False)
    add("lesson", cmd_lesson, ("role", {"nargs": "?", "metavar": "writer", "help": "the role that writes the record; from 3.3 it must be given"}), ("--task", {"help": "the task it came from"}), "--text", ("--owner", {"action": "store_true"}), "--source", "--check",
        ("--scope", {"help": "component:<name> | kind:<code|documents> | depth:<light|standard|deep> | all"}), "--cost", ("--refuse", {"action": "store_true"}),
        ("--as", {"dest": "form", "choices": ["probe", "gate", "setting", "test", "text"], "help": "what the lesson becomes, the strongest form first"}), ("--trait", {"help": "with --as probe: the trait whose cards answer the question"}),
        ("--replaces", {"help": "with --as probe: the question of a full trait that this one replaces"}), ("--thing", {"help": "with --as gate or setting: the duty of the depth table, or the key"}),
        ("--why-text", {"help": "with --as text: why no machine can check it"}), ("--class", {"dest": "class_", "help": "what the lesson is about: a trait or a duty of the depth table"}),
        ("--instead-of", {"dest": "instead", "help": "the rule this takes the place of, for example L3"}),
        ("--retire", {"help": "the rules to retire: L3, or L3,L9, or L3-L40, or all"}), ("--keep", {"help": "with --retire: the rules of that row that stay"}), "--reason", role=False)
    from team_docs import cmd_docs_check
    from team_retract import cmd_retract
    from team_fresh import cmd_fetch
    from team_ci import WAYS, cmd_ci
    from team_settings import cmd_settings
    from team_local import cmd_publish, cmd_replay, cmd_turn_text, cmd_unsaved
    from team_programs import cmd_programs, cmd_run_bg
    add("publish", cmd_publish)
    add("replay", cmd_replay, ("--kept", {"help": "the commit that holds the records of before"}))
    add("unsaved", cmd_unsaved, ("--drop", {"type": int, "help": "the number of a refused command that is given up"}), "--reason",
        ("--saved", {"type": int, "help": "asked by the save: so many lines of the log are shared now"}),
        ("--board", {"action": "store_true", "help": "asked by the save: build the board and the page in the same start"}))
    from team_checks import cmd_checked
    from team_train import cmd_candidate
    add("design", cmd_design, "task", ("--file", {"dest": "table", "help": "a file with one row for each moment: \"<moment> x <what goes away or happens twice there> -> <what then>\""}),
        ("--cause", {"help": "after several verdicts NOT PASS: the one rule all open defects break"}))
    add("design-read", cmd_design_read, "task", ("--result", {"choices": ["pass", "gaps"]}), "--text")
    add("prove", cmd_prove, "task", ("--point", {"help": "the acceptance point its test belongs to"}), ("--fault", {"action": "append", "default": [], "metavar": "PATCH", "help": "a patch (git diff) that makes the product wrong in one place; once for each fault"}),
        ("--red-on", {"metavar": "COMMIT", "help": "in place of a fault: an older commit that has the defect"}), "--commit", ("--chosen-by", {"help": "the role or tool that chose the faults: the builder does not choose its own"}),
        ("--root", {"help": "the code folder"}), ("--kept", {"help": argparse.SUPPRESS}), ("words", {"nargs": "*", "metavar": "-- <test command>"}))
    add("ci", cmd_ci, ("--where", {"choices": WAYS, "help": "where the heavy checks run: on this computer, on the CI machine, or there and here when it does not answer"}), ("--repository", {"help": "owner/name on the code host"}),
        ("--workflow", {"help": "the file of the workflow, for example heavy.yml"}), ("--label", {"help": "the label the machine has"}), ("--month-most", {"type": float, "help": "the most money a month; 0: no ceiling"}),
        ("--per-minute", {"type": float, "help": "what one minute of the machine costs"}), ("--jobs", {"type": int, "help": "how many jobs run side by side there; given to the workflow as its input jobs"}), ("--measure", {"metavar": "WHY", "help": "the owner takes the machine as the measure, because no computer of the team can run the tests"}), ("--may-push", {"action": "store_true"}),
        "--owner-said", ("--branches", {"action": "store_true", "help": "list the check branches"}), ("--clean", {"action": "store_true", "help": "delete those the kit made and whose run is recorded"}), "--root")
    add("fetch", cmd_fetch, ("--orders", {"type": float, "metavar": "SECONDS", "help": argparse.SUPPRESS}))
    add("retract", cmd_retract, "task", ("--reason", {"help": "why it is taken back"}), ("--proof", {"metavar": "ID", "help": "a proof of your own that was made on the wrong commit"}))
    add("candidate", cmd_candidate, ("task", {"nargs": "?", "help": "the tasks it holds, for example 07,08; without it every task with a PASS"}), ("--without-proofs", {"help": "with --move: why the proofs of its deep tasks are not repeated on it; kept in the merge records"}), ("--ahead", {"action": "store_true", "help": "join and test the reported cards while they are reviewed; with --move: land that commit when each has its PASS on it"}), ("--move", {"action": "store_true", "help": "the development branch goes forward to the checked candidate, and each task gets its merge record"}),
        ("--prove", {"action": "store_true", "dest": "again", "help": "plant the caught faults of its deep tasks again on the candidate"}), ("--on", {"metavar": "COMMIT", "help": "with --prove: a merge that is recorded already, with its tasks"}),
        ("--root", {"help": "the code folder"}), "--owner-said")
    add("settings", cmd_settings, role=False)
    add("turn", cmd_turn, ("--start", {"action": "store_true"}), ("--end", {"action": "store_true"}), ("--holds", {"type": int, "default": 0}), "--reason")
    add("list-check", cmd_list, "task", ("--result", {"choices": ["pass", "fail"]}), "--evidence")
    add("list-final", cmd_list, "task", ("--traits", {"help": "the traits of the card, from the table it prints: \"once,limit\", or \"none: <why>\""}))
    add("list-read", cmd_list, "task", ("--change", {"action": "store_true", "help": "a small change of a list that was read already: this one step stands for its check, the final word and the reading"}), "--evidence", ("--fault", {"action": "append", "help": "what the builder breaks on purpose to see that a test finds it, in words; once for each. Whoever writes it is not the builder of the card; also after the start"}), ("--traits-add", {"help": "traits the product manager did not see: the reviewer is the second pair of eyes"}))
    add("docs-check", cmd_docs_check, "task", "--evidence")
    add("checked", cmd_checked, ("role", {"nargs": "?"}), ("task", {"nargs": "?"}), "--commit", ("--result", {"choices": ["pass", "fail", "void"], "help": "void: NOT A RESULT, a time-out on an overloaded computer"}), ("--may", {"choices": ["full"], "help": "asked by checks.sh: is this check this role's to run? Nothing is written"}), "--command",
        ("--minutes", {"type": int}), "--root", ("--body", {"help": "of a failed run: its last lines; its builder gets them"}), ("--load", {"type": float}), ("--processors", {"type": int}), ("--waited", {"type": int}), ("--run", {"help": "the facts of the run, as the RUN line of checks.sh prints them"}), ("--show", {"help": "the task whose check runs are shown"}), role=False)
    add("turn-text", cmd_turn_text, ("--ended", {"action": "store_true"}))
    from team_copies import PURPOSES, cmd_copies, cmd_copy, cmd_helper
    add("copy", cmd_copy, "task", "--commit", "--branch", "--root", ("--for", {"dest": "purpose", "choices": PURPOSES, "default": "review"}))
    add("helper", cmd_helper, "task")
    add("copies", cmd_copies, ("--remove", {"help": "a task: its copies, each one that holds nothing of its own"}), ("--remove-ended", {"action": "store_true"}))
    add("run-bg", cmd_run_bg, ("words", {"nargs": argparse.REMAINDER}), "--cwd", "--minutes")
    add("programs", cmd_programs, ("--stop-mine", {"action": "store_true"}), ("--minutes", {"help": "the jobs that run need so many minutes more"}))
    add("decide", cmd_decide, ("role", {"nargs": "?", "metavar": "writer", "help": "the role that writes the record; from 3.3 it must be given"}), ("--task", {"help": "the task it settles; without it the decision is a rule for the whole project"}), ("--asked-by", {"required": True}),
        ("--question", {"required": True}), ("--decision", {"required": True}), ("--reason", {"required": True}),
        ("--effect", {"help": "what a program may do on it: stays-off=<branch> or without-run=<test or place>; without it the decision is read by people only"}), ("--answer", {"choices": ["yes", "no"], "help": "the answer the effect stands on"}),
        ("--by", {"default": HUB, "choices": [HUB, "owner", "product-manager"]}), role=False)
    add("search", cmd_search, "word", ("--kind", {"choices": KINDS}), "--task", ("--role", {"dest": "by"}), "--since", ("--limit", {"type": int, "default": 30}),
        ("--full", {"action": "store_true"}), role=False)
    add("history", cmd_history, "task", role=False)
    add("plan", cmd_plan, ("--all", {"action": "store_true"}), ("--json", {"action": "store_true"}),
        ("--next", {"action": "store_true", "dest": "next_up", "help": "for each lane: what starts next, and why each waiting card waits"}),
        ("--chain", {"action": "store_true", "help": "the shape of the plan: the longest chain, what blocks most, what is free"}), role=False)
    add("board", cmd_board, role=False)
    return p


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):   # the name of a file is bytes: one that is no UTF-8 is printed as it is
        stream.reconfigure(errors="surrogateescape")
    sys.stdout = Printed(sys.stdout)
    cut = sys.argv.index("--") if "--" in sys.argv and sys.argv[1:2] in (["prove"], ["cause"]) else len(sys.argv)   # what stands behind -- is the test command: its options are not the tool's
    dry = "--dry-run" in sys.argv[1:cut]
    args = parser().parse_args([x for x in sys.argv[1:cut] if x != "--dry-run"])
    if args.verb not in WHAT_IT_DOES:   # the definition of an agent: a tool says first whether it reads, proposes or acts
        sys.exit(f"REFUSED team.py {args.verb} has no kind in team_define.KINDS (reads, proposes or acts), so no agent may use it")
    if dry and args.fn.__name__ in ON_COMPUTER:
        sys.exit(print(f"DRY RUN: team.py {args.command} acts on this computer and writes no record. Nothing was done."))
    if args.fn is cmd_prove:   # it says itself what a dry run would do: a run in a copy of the state would run the tests
        args.dry, dry, args.words = dry, False, args.words + sys.argv[cut + 1:]
    if args.fn is cmd_cause:
        args.words += sys.argv[cut + 1:]
    if dry and args.fn is not cmd_check:   # every check runs, in a copy of the state: nothing is written here
        sys.exit(dry_run([x for x in sys.argv[1:] if x != "--dry-run"]))
    mine, named = stored_role()
    if named:   # the stored role wins: a chat cannot name itself another role
        sys.exit(f"REFUSED This folder holds the role {mine}, and TEAM_ROLE says {named}. One folder is one role: TEAM_ROLE cannot change it. "
                 f"A second role works in a folder of its own (the installer of the kit with --role {named})")
    if mine and mine != HUB and args.fn.__name__ in HUB_ONLY:   # these write the coordinator's own files: the save would refuse them later, so say it now
        sys.exit(f"REFUSED This chat is {mine}. {HUB_ONLY[args.fn.__name__]} is recorded by the coordinator alone. Send it what you know: "
                 f"team.py send {mine} --to {HUB} --type info --subject \"<what should be recorded, and why>\"")
    if args.fn.__name__ in HUB_ONLY and args.role is None:   # one form for every command that writes: the role first. The old form is read for one version
        args.role = HUB
        print(f"NOTE: from 3.3 this command is team.py {args.command} <role> ...: the role that writes the record comes first (team.py {args.command} {HUB} ...).", file=sys.stderr)
    elif args.fn.__name__ in HUB_ONLY and args.role != HUB:
        sys.exit(f"REFUSED {HUB_ONLY[args.fn.__name__]} is recorded by the coordinator alone: team.py {args.command} {HUB} ...")
    if mine and getattr(args, "role", None) and args.role != mine and args.fn.__name__ not in READ_ONLY:
        print(f"REFUSED This chat is {mine}. It cannot write records as {args.role}")
        sys.exit(1)
    try:
        from team_local import begin, keep_command
        from team_project import secret_check
        arguments(args)
        secret_check(args)
        emit("command", args)   # what holds a whole kind of command for a role: it is no whole agent yet, or its folder was given another role by hand
        begin(args, sys.argv[1:])
        try:
            code = args.fn(args) or 0
        except SystemExit as end:   # the command did its work and says with its exit code that something is owed
            code = end.code
            if not isinstance(code, int):
                raise
        keep_command(args, sys.argv[1:])
        sys.stdout.flush()
        sys.exit(code)
    except Refused as why:
        from team_fresh import once_more
        more = once_more(args, sys.argv[1:])
        emit("refused", args.verb, str(why))
        sys.exit(f"REFUSED {why}{more}")
    except OSError as why:   # a folder or file of the state that cannot be read or written
        sys.exit(f"REFUSED {why.filename or 'a file of the state'} cannot be read or written: {why.strerror or why}. Nothing was recorded")
    except Exception as why:   # a value nobody here knows: one line that names the record, never the inside of the tool
        UNDO.back()
        at = traceback.extract_tb(why.__traceback__)[-1]
        sys.exit(f"REFUSED The tool cannot go on, and nothing was recorded: {type(why).__name__} {why} ({os.path.basename(at.filename)} line {at.lineno}). Read last: {', '.join(LAST) or 'no record'}. "
                 f"The records are as they were. This is a fault of the tool, or a value that it does not know: change no record for it. Tell the {HUB} this line; the way on is the version of the tool (team.py doctor compares it)")
