# Sample runs

Sample outputs must come from **real jobs-API + Gemini calls** (the first sample was generated with Adzuna, others may use Jooble: check each brief's run notes), so none are fabricated here. Generate them with your keys:

```powershell
python cli.py --role "Data Analyst" --location "Bangalore" --out samples/01_clear_data_analyst_bangalore
python cli.py --role "Engineer" --location "Texas" --out samples/02_ambiguous_engineer_texas
```

Each folder gets `brief.json`, `brief.md` and `questions.json` (the clarifying questions and your answers;
`[]` for the clear request). Commit the folders afterwards.
