#!/usr/bin/env python
"""
Safe Bot Restarter - Reloads the bot without killing the process
Uses file-based signaling to trigger a graceful restart
"""
import os
import sys
import time
import signal
import subprocess
from pathlib import Path

BOT_SCRIPT = Path(__file__).parent / "bot.py"
RESTART_SIGNAL = Path(__file__).parent / ".." / "logs" / "restart.signal"
LOG_FILE = Path(__file__).parent / ".." / "logs" / "bot_errors.log"

def check_bot_running():
    """Check if bot process is running"""
    try:
        result = subprocess.run(
            ['tasklist', '/FI', 'IMAGENAME eq python.exe'],
            capture_output=True, text=True
        )
        return 'python.exe' in result.stdout
    except Exception as e:
        print(f"Error checking bot status: {e}")
        return False

def trigger_restart():
    """Create restart signal file"""
    RESTART_SIGNAL.parent.mkdir(parents=True, exist_ok=True)
    RESTART_SIGNAL.write_text(str(time.time()))
    print(f"Restart signal created: {RESTART_SIGNAL}")

def view_recent_errors():
    """Show recent errors from log file"""
    if LOG_FILE.exists():
        print(f"\nRecent errors from {LOG_FILE}:")
        print("=" * 60)
        try:
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                lines = f.readlines()
                # Show last 50 lines
                for line in lines[-50:]:
                    print(line.rstrip())
        except Exception as e:
            print(f"Error reading log: {e}")
        print("=" * 60)
    else:
        print("No error log file found")

def main():
    print("Bot Restarter")
    print("=" * 60)
    
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        
        if command == 'restart':
            print("\nTriggering bot restart...")
            trigger_restart()
            print("Bot will restart on next check cycle")
            
        elif command == 'status':
            running = check_bot_running()
            print(f"\nBot Status: {'RUNNING' if running else 'STOPPED'}")
            
        elif command == 'errors':
            view_recent_errors()
            
        elif command == 'logs':
            if LOG_FILE.exists():
                print(f"\nFull log file: {LOG_FILE}")
                with open(LOG_FILE, 'r', encoding='utf-8') as f:
                    print(f.read())
            else:
                print("No log file found")
        else:
            print(f"Unknown command: {command}")
            print("Usage: python restart_bot.py [restart|status|errors|logs]")
    else:
        print("\nAvailable commands:")
        print("  restart  - Trigger a graceful bot restart")
        print("  status   - Check if bot is running")
        print("  errors   - View recent errors (last 50 lines)")
        print("  logs     - View full error log")
        print("\nExample: python restart_bot.py restart")

if __name__ == "__main__":
    main()
