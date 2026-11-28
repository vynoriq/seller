@echo off
REM Double-click to start Vynoriq Seller. Needs Python 3.10 or newer (python.org).
cd /d "%~dp0"
py -3 -m vynoriq_seller 2>nul || python -m vynoriq_seller
pause
