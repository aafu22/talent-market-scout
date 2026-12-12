param([switch]$ValidateOnly)

$ErrorActionPreference = "Stop"

# Run from the repository root, regardless of the caller's current directory.
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $ProjectRoot
try {
    if (-not $ValidateOnly -and -not (Test-Path ".env")) {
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

    if (-not $ValidateOnly) {
        # Scenario 1: should pass the clarity check without an interrupt.
        Invoke-SampleRun -Role "Data Analyst" -Location "Bangalore" -OutputDirectory "samples/01_clear_data_analyst_bangalore"

        # Scenario 2: answer the agent's actual questions in the terminal.
        # Role/domain: Software Engineer. City/metro: any city in Texas (e.g. Austin or Houston).
        Invoke-SampleRun -Role "Engineer" -Location "Texas" -OutputDirectory "samples/02_ambiguous_engineer_texas"
    }
    else {
        Write-Host "Validation-only mode: existing sample files will be checked; no API calls will be made." -ForegroundColor Yellow
    }

    Write-Host ""
    Write-Host "=== Validating generated sample files ===" -ForegroundColor Cyan

    function Get-JsonArrayCount {
        param([AllowNull()][object]$Value)
        if ($null -eq $Value) { return 0 }
        if ($Value -is [System.Array]) { return $Value.Length }
        return 1
    }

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
    $clearQAValue = Get-Content (Join-Path $clearDir "questions.json") -Raw | ConvertFrom-Json
    $clearQACount = Get-JsonArrayCount -Value $clearQAValue
    $clearRunQuestionCount = Get-JsonArrayCount -Value $clearBrief.run_notes.questions_asked
    Write-Host "Clear sample: questions.json=$clearQACount; brief.run_notes.questions_asked=$clearRunQuestionCount"
    if ($clearBrief.role -notmatch "(?i)data analyst") { throw "Clear sample role does not match Data Analyst: $($clearBrief.role)" }
    if ($clearBrief.location -notmatch "(?i)bangalore|bengaluru") { throw "Clear sample location does not match Bangalore: $($clearBrief.location)" }
    if ($clearQACount -ne 0 -or $clearRunQuestionCount -ne 0) {
        throw "Clear request should not ask clarification questions."
    }
    if (@($clearBrief.sample_postings).Count -eq 0) { throw "Clear sample contains no real posting evidence." }

    $ambiguousDir = "samples/02_ambiguous_engineer_texas"
    $ambiguousBrief = Read-Brief -Directory $ambiguousDir
    $ambiguousQAValue = Get-Content (Join-Path $ambiguousDir "questions.json") -Raw | ConvertFrom-Json
    $ambiguousQACount = Get-JsonArrayCount -Value $ambiguousQAValue
    $ambiguousRunQuestionCount = Get-JsonArrayCount -Value $ambiguousBrief.run_notes.questions_asked
    $ambiguousAnswerCount = Get-JsonArrayCount -Value $ambiguousBrief.run_notes.answers_given
    Write-Host "Ambiguous sample: questions.json=$ambiguousQACount; questions asked=$ambiguousRunQuestionCount; answers=$ambiguousAnswerCount"
    if ($ambiguousQACount -lt 1 -or $ambiguousQACount -gt 3) {
        throw "Ambiguous sample must record between one and three clarifying Q&A pairs."
    }
    if ($ambiguousBrief.location -notmatch "(?i)(\\btexas\\b|\\btx\\b)") {
        throw "Ambiguous sample must remain in Texas after clarification (Texas or TX accepted). Actual location: $($ambiguousBrief.location)"
    }
    if ($ambiguousBrief.role -match "^Engineer$") {
        throw "Ambiguous sample still has the unresolved generic role 'Engineer'."
    }
    if (@($ambiguousBrief.sample_postings).Count -eq 0) { throw "Ambiguous sample contains no real posting evidence." }
    if ($ambiguousRunQuestionCount -ne $ambiguousQACount -or
        $ambiguousAnswerCount -ne $ambiguousQACount) {
        throw "questions.json and brief.json run_notes do not contain matching Q&A history."
    }

    Write-Host ""
    Write-Host "SUCCESS: both sample runs have brief.json, brief.md and questions.json, and passed the scenario checks." -ForegroundColor Green
    Write-Host "Review the actual postings, salary figures, and Q&A before committing these files."
}
finally {
    Pop-Location
}
