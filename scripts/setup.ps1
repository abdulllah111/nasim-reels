$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    foreach ($tool in @('ffmpeg', 'ffprobe')) {
        if (-not (Get-Command $tool -CommandType Application -ErrorAction SilentlyContinue)) {
            throw "NEED_FFMPEG: install FFmpeg and add ffmpeg and ffprobe to PATH."
        }
    }

    $venvPython = Join-Path $PWD '.venv/Scripts/python.exe'
    if (Test-Path $venvPython) {
        & $venvPython -c "import mediapipe, cv2, PIL, numpy, faster_whisper"
        if ($LASTEXITCODE -eq 0) {
            Write-Output 'READY'
            return
        }
    } else {
        if (Get-Command py -CommandType Application -ErrorAction SilentlyContinue) {
            & py -3 -m venv .venv
        } elseif (Get-Command python -CommandType Application -ErrorAction SilentlyContinue) {
            & python -m venv .venv
        } else {
            throw "NEED_PYTHON: install Python 3.11 or 3.12 and run setup again."
        }
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
    }

    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the Python dependencies.' }
    & $venvPython -c "import mediapipe, cv2, PIL, numpy, faster_whisper"
    if ($LASTEXITCODE -ne 0) { throw 'The installed dependencies could not be imported.' }
    Write-Output 'READY'
} finally {
    Pop-Location
}
