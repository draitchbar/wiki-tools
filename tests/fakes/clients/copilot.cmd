@rem A fake copilot for the start commands' tests (fake_client.py), on Windows.
@"%FAKE_CLIENT_PYTHON%" -X utf8 "%~dp0fake_client.py" copilot %*
@exit /b %ERRORLEVEL%
