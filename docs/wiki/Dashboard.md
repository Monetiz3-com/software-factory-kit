# Dashboard

The dashboard is one file, `DASHBOARD.html`. It needs no network and no login. The tool builds it from the records.

![Top of the dashboard: tasks done, progress over time, four numbers and what waits for you](images/dashboard-top.png)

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
| Finished tasks over time | A chart |
| Four numbers | Done, in work now, not started, on the main branch |
| Waiting for you | Each question and each thing you have to do, and in which chat |
| Team | Each role that has started, and its last record |
| Tasks in work, Latest activity | What happens now |

| Folded | What it holds |
|---|---|
| Waits for a person | The same list as a table, with the tasks behind each line |
| Goal | The goal, when it is reached, and what you agreed |
| Key numbers | Done, merged, on the main branch, in review, blocked, reviews and more |
| Challenges and open questions | What is in the way, and who has to act |
| Rows | Where tasks queue |
| Every task | One row for each task, with a search field |
| How a task moves, How tasks are connected | The steps, the longest chain, what starts next |
| Architecture | The components, how they use each other, and the flows |
| Agents: health and model | The state of each role |
| Recent decisions, Lessons, Documents still owed | The memory of the project |

![Tasks in work and the latest activity](images/dashboard-tasks.png)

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
