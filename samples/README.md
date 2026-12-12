# Sample runs

These two runs are the assessment's evidence artifacts. Generate them with the real jobs provider and Gemini model configured in your local `.env`; do not fabricate or hand-edit posting counts, salaries, employers, skills, URLs, or Q&A.

## Generate both runs (Windows / PowerShell)

From the repository root, activate your virtual environment, install requirements, and run:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\samples\generate_samples.ps1
```

The script invokes the real CLI for both scenarios, prompts you to answer the ambiguous request's actual clarification questions, and validates the output before declaring success. It accepts both `Texas` and its standard state abbreviation `TX` in the final location. The validator treats an empty JSON array as zero questions (including when PowerShell surfaces it as `$null`).

To validate outputs that have already been generated without spending any more API calls, run:

```powershell
.\\samples\\generate_samples.ps1 -ValidateOnly
```

Suggested answers for the ambiguous example are:

- Role/domain: `Software Engineer`
- City/metro: `Austin, Texas`

Answer the questions the agent actually asks. If it asks a combined question or phrases it differently, use the corresponding answers in order.

## Required scenarios and files

| Scenario | Input | Expected behavior |
|---|---|---|
| Clear request | `Data Analyst`, `Bangalore` | No clarification pause; `questions.json` is an empty array. |
| Ambiguous request | `Engineer`, `Texas` | One to three clarifying Q&A pairs, followed by a resumed run whose final role is specific and location remains in Texas. |

Each scenario folder must contain:

- `brief.json` — the Pydantic-validated market brief, with evidence, recommendations, outlook, and run notes.
- `brief.md` — readable rendering of the same brief.
- `questions.json` — actual question/answer pairs recorded by the graph; `[]` for the clear request.

Output directories:

- `01_clear_data_analyst_bangalore/`
- `02_ambiguous_engineer_texas/`

## Review before committing

The generator checks that all six files exist and are non-empty, that the clear request did not pause, that the ambiguous request recorded Q&A, and that the resulting ambiguous brief still targets Texas. It also checks the sample evidence is non-empty.

You must still manually review the final artifacts:

1. Open several `sample_postings` URLs and confirm role and location relevance.
2. Check that salary numbers are traceable to postings; a missing salary band is correct when there are fewer than three usable disclosures.
3. Confirm run notes disclose sparse data, broadening, API errors, and assumptions honestly.
4. Check that the ambiguous scenario's answers in `questions.json` match what you actually entered.

If the API cannot find relevant postings after the retries, fix the search/provider issue and rerun. Do not invent a brief to fill the folder.

## Legacy file note

The previous folder `02_ambiguous_engineer_texas` contained an old run whose answers changed the location to Delhi, India. That output is preserved under `archive/legacy_engineer_delhi/` for traceability and is **not** an assessment sample. Regenerate the Texas scenario before submission.

Never commit `.env`, API keys, or the confidential assessment PDF.
