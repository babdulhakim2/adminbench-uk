# Contributing to Admin Gym

People who do UK business admin for a living are as useful here as people who write code. If a task looks wrong or unrealistic, please open an issue.

## What makes a good task

- **It is real work.** The agent has to work something out from the documents. Copying a value from a page into a form is not enough.
- **It has one right answer.** Someone competent would reach it from the documents alone.
- **It follows published rules.** Link the guidance you relied on. If the guidance leaves room for judgement, settle it in one of the documents.
- **It uses made-up people and companies.** Use `.example` email addresses and `01632 960xxx` phone numbers.

Following instructions and policy can be part of a task, but should not be the main difficulty. Most models already do that well.

## Add variety to an existing family

Edit the family's function in `admin_gym/generator.py`. If the change affects the answer, update the matching test in `tests/test_generator.py`. That test must reach the answer from the documents, never from the generator's own values.

## Add a new family

1. Add the form pages to `services/portal`. Check the format of what is entered, never whether it is right.
2. Add its completeness rules to `services/mock-crm/server.js`, and its ID prefix to the seed patterns in `services/portal/app/routes.js` and `services/audit-sink/server.js`, and to `taskListPath` in `services/document-server/server.js`.
3. Add a generator function and list it in `FAMILIES`.
4. Add a scorer in `admin_gym/scoring.py` and a solver in `admin_gym/oracle.py`.
5. Add a test that solves it from the documents, and add the family to `tests/test_env.py`.

## Add a hand-written case

These suit situations that are hard to generate, such as conflicting evidence. See [`tasks/README.md`](tasks/README.md).

## Pull requests

Keep each one to a single change and run `pytest` first. Questions are welcome in an issue.
