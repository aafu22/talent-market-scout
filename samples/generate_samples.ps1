$ErrorActionPreference = "Stop"

# Run from the repository root, regardless of the caller's current directory.
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $ProjectRoot
try {
    if (-not (Test-Path ".env")) {
        throw "Missing .env. Copy .env.example to .env and add your Gemini and jobs-provider API keys first."
    }

    function Invoke-SampleRun {
        param(
            [Parameter(Mandatory = $true)][string]$Role,
            [Parameter(Mandatory = $true)][string]$Location,
            [Parameter(Mandatory = $true)][string]$OutputDirectory
        )

        Write-Host "`n=== Generating: $Role / $Location ===" -ForegroundColor Cyan
        & python cli.py --role $Role --location $Location --out $OutputDirectory
        if ($LASTEXITCODE -ne 0) {
            throw "The agent failed for '$Role' / '$Location' (exit code $LASTEXITCODE). Check the API credentials and run output."
        }
    }

    # Scenario 1: should pass the clarity check without an interrupt.
    Invoke-SampleRun -Role "Data Analyst" -Location "Bangalore" -OutputDirectory "samples/01_clear_data_analyst_bangalore"

    # Scenario 2: answer the agent's actual questions in the terminal.
    # Suggested answers when asked:
    #   Role/domain: Software Engineer
    #   City/metro: Austin, Texas
    Invoke-SampleRun -Role "Engineer" -Location "Texas" -OutputDirectory "samples/02_ambiguous_engineer_texas"

    Write-Host ""
    Write-Host "=== Validating generated sample files ===" -ForegroundColor Cyan

    function Read-Brief {
        param([string]$Directory)
        foreach ($Name in @("brief.json", "brief.md", "questions.json")) {
            $Path = Join-Path $Directory $Name
            if (-not (Test-Path $Path)) { throw "Missing required sample file: $Path" }
            if ((Get-Item $Path).Length -eq 0) { throw "Sample file is empty: $Path" }
        }
        return (Get-Content (Join-Path $Directory "brief.json") -Raw | ConvertFrom-Json)
    }

    $clearDir = "samples/01_clear_data_analyst_bangalore"
    $clearBrief = Read-Brief -Directory $clearDir
    $clearQA = @(Get-Content (Join-Path $clearDir "questions.json") -Raw | ConvertFrom-Json)
    if ($clearBrief.role -notmatch "data analyst") { throw "Clear sample role does not match Data Analyst: $($clearBrief.role)" }
    if ($clearBrief.location -notmatch "bangalore") { throw "Clear sample location does not match Bangalore: $($clearBrief.location)" }
    if ($clearQA.Count -ne 0 -or @($clearBrief.run_notes.questions_asked).Count -ne 0) {
        throw "Clear request should not ask clarification questions."
    }
    if (@($clearBrief.sample_postings).Count -eq 0) { throw "Clear sample contains no real posting evidence." }

    $ambiguousDir = "samples/02_ambiguous_engineer_texas"
    $ambiguousBrief = Read-Brief -Directory $ambiguousDir
    $ambiguousQA = @(Get-Content (Join-Path $ambiguousDir "questions.json") -Raw | ConvertFrom-Json)
    if ($ambiguousQA.Count -lt 1 -or $ambiguousQA.Count -gt 3) {
        throw "Ambiguous sample must record between one and three clarifying Q&A pairs."
    }
    if ($ambiguousBrief.location -notmatch "texas") {
        throw "Ambiguous sample must remain in Texas after clarification. Actual location: $($ambiguousBrief.location)"
    }
    if ($ambiguousBrief.role -match "^Engineer$") {
        throw "Ambiguous sample still has the unresolved generic role 'Engineer'."
    }
    if (@($ambiguousBrief.sample_postings).Count -eq 0) { throw "Ambiguous sample contains no real posting evidence." }
    if (@($ambiguousBrief.run_notes.questions_asked).Count -ne $ambiguousQA.Count -or
        @($ambiguousBrief.run_notes.answers_given).Count -ne $ambiguousQA.Count) {
        throw "questions.json and brief.json run_notes do not contain matching Q&A history."
    }

    Write-Host ""
    Write-Host "SUCCESS: both sample runs have brief.json, brief.md and questions.json, and passed the scenario checks." -ForegroundColor Green
    Write-Host "Review the actual postings, salary figures, and Q&A before committing these files."
}
finally {
    Pop-Location
}
