@rem A fake claude for the start commands' tests (fake_client.py), on Windows.
@"%FAKE_CLIENT_PYTHON%" -X utf8 "%~dp0fake_client.py" claude %*
@exit /b %ERRORLEVEL%
