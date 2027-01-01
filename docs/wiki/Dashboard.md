# Dashboard

The dashboard is one file, `DASHBOARD.html`. It needs no network and no login. The tool builds it from the records.

![Top of the dashboard: tasks done, the owner summary, progress over time and four numbers](images/dashboard-top.png)

## Open it

```text
../team/coordinator/state/DASHBOARD.html
```

Every role has its own copy, as new as its last save or update. An open page reads its file again every 30 seconds. The copy in the folder `state` beside your project does not update itself. From your project folder:

```bash
git -C ../state pull origin team-state
```

## Read it from the top

The page opens with one number, then what matters now. Everything else is folded; open a part by its title.

| Open at once | What it tells you |
|---|---|
| Tasks done | For example "3 of 6 tasks are done", how old the records are, and one line on what is wrong |
| Owner summary | The phase, whether the plan still matches what you agreed to, forecasts, costs and the latest risk, as the team wrote them. A line without a record says "No entry recorded" |
| Finished tasks over time | A chart |
| Four numbers | Done, in work now, not started, on the main branch |
| Waiting for you | Each question and each thing you have to do, and in which chat |
| Team | Each role, also one that has not started, and its last record |
| Tasks in work, Latest activity | What happens now |

| Folded | What it holds |
|---|---|
| Waits for a person | The same list as a table, with the tasks behind each line |
| Goal | The goal, when it is reached, what you agreed, what has to be ready and who takes care of it, the tokens and the cost of each agent, and every planning note |
| Key numbers | Done, merged, on the main branch, in review, blocked, reviews and more |
| Challenges and open questions | What is in the way, and who has to act |
| Rows | Where tasks queue |
| Every task | One row for each task, with a search field |
| How a task moves, How tasks are connected | The steps, the longest chain, what starts next |
| Architecture | The components, how they use each other, and the flows |
| Agents: health and model | The state of each role |
| Recent decisions | The register of your decisions: blocking, can wait, answered, decided by default or given to a role. Below it, the other decisions |
| Lessons, Documents still owed | The memory of the project |

![What waits for you, the team and the tasks in work](images/dashboard-tasks.png)

Under **Goal** you find what has to be ready and what each agent used:

![What has to be ready before the plan and before building, and the tokens and the cost of each agent](images/dashboard-ready.png)

The pictures show an invented shop, and its token numbers and prices are invented too.

When the newest record on the page is more than an hour old, the page says so.

## Three numbers for "finished"

- **Tasks done:** verified, merged, documents checked.
- **Merged into the development branch:** the code is there; documents may still be open.
- **On the main branch:** what you approved and what was merged there.

## Show it to others

Send the file. Or let the coordinator record a command that copies the page to a place you have, and its address:

```bash
python3 ../state/team.py setting coordinator --key publish.command --value "<your copy command>"
python3 ../state/team.py setting coordinator --key publish.url --value "<the address>"
```

The page names your project, your tasks and your questions. A hosted page may cost money. Choose a place that fits. Put no key into the command. Copying to a real host was not tested.

The page was looked at in Chromium, light and dark. Other browsers and the print form were not looked at.

---

← [Owner's decisions](Owner's-decisions.md) · [Documentation](Home.md) · [The agents](Roles.md) →
