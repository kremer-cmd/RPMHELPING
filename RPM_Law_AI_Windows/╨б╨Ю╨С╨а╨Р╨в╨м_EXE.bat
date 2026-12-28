@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Этот способ требует Python на компьютере.
echo Если не хочешь устанавливать Python, используй инструкцию README.txt:
echo GitHub Actions соберёт EXE автоматически в облаке.
echo.
where py >nul 2>nul || (echo Python не найден. Используй сборку через GitHub Actions. & pause & exit /b 1)
py -m pip install --upgrade pyinstaller
py -m PyInstaller --noconfirm --clean --onefile --windowed --name "RPM Law AI" --add-data "laws.json;." rpm_law_ai.py
if exist "dist\RPM Law AI.exe" (echo ГОТОВО: dist\RPM Law AI.exe) else (echo Ошибка сборки.)
pause
