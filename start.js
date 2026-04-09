#!/usr/bin/env node
/**
 * Maharaga Starter - Starts both Python (Neonize) and Node.js (Qwen Manager)
 * Can run as standalone or as Windows Service with sleep prevention
 */

import { spawn, execSync } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';
import { platform } from 'os';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// Track child processes for graceful shutdown
let qwenManager = null;
let neonizeBot = null;
let powerRequestHandle = null;

/**
 * Prevent Windows from sleeping/hibernating
 * Uses powercfg to create a power request that blocks sleep
 */
function preventWindowsSleep() {
  if (platform() !== 'win32') {
    console.log('[start.js] Not on Windows, skipping sleep prevention');
    return;
  }

  try {
    // Create a power request to prevent sleep
    execSync('powercfg -requestsoverride PROCESS "node.exe" SYSTEM', { stdio: 'ignore' });
    execSync('powercfg -requestsoverride PROCESS "node.exe" AWAYMODE', { stdio: 'ignore' });
    console.log('[start.js] Windows sleep prevention enabled');
  } catch (error) {
    console.warn('[start.js] Failed to set power override (run as Administrator for this feature):', error.message);
  }
}

/**
 * Allow Windows to sleep again (cleanup)
 */
function allowWindowsSleep() {
  if (platform() !== 'win32' || !powerRequestHandle) {
    return;
  }

  try {
    execSync('powercfg -requestsoverride PROCESS "node.exe"', { stdio: 'ignore' });
    console.log('[start.js] Windows sleep prevention disabled');
  } catch (error) {
    console.warn('[start.js] Failed to clear power override:', error.message);
  }
}

function startProcess(command, args, name, color) {
  console.log(`\n${color}Starting ${name}...`);

  const proc = spawn(command, args, {
    cwd: __dirname,
    stdio: 'inherit',
    shell: true
  });

  proc.on('error', (err) => {
    console.error(`${color}${name} failed:`, err.message);
  });

  proc.on('exit', (code) => {
    console.log(`${color}${name} exited with code ${code}`);
    if (code !== 0 && code !== null) {
      console.error(`${color}${name} crashed!`);
      process.exit(code);
    }
  });

  return proc;
}

async function main() {
  console.log('=======================================================');
  console.log('  Maharaga - WhatsApp + Qwen Bridge System');
  console.log('=======================================================\n');

  // Enable sleep prevention if running as Windows Service
  const isService = process.argv.includes('--service');
  if (isService) {
    console.log('[start.js] Running as Windows Service - enabling sleep prevention');
    preventWindowsSleep();
  }

  // Check if Python dependencies are installed
  try {
    const { execSync } = await import('node:child_process');
    execSync('python -c "import neonize"', { stdio: 'ignore' });
  } catch {
    console.error('Python dependencies not installed!');
    console.error('   Run: pip install -r requirements.txt\n');
    process.exit(1);
  }

  // Check if Node.js dependencies are installed
  try {
    const { existsSync } = await import('node:fs');
    if (!existsSync(path.join(__dirname, 'node_modules'))) {
      throw new Error('node_modules not found');
    }
  } catch {
    console.error('Node.js dependencies not installed!');
    console.error('   Run: npm install\n');
    process.exit(1);
  }

  console.log('All dependencies installed\n');

  // Start Node.js Qwen Manager first
  qwenManager = startProcess(
    'npx',
    ['tsx', 'src/index.ts'],
    'Qwen Manager',
    '\x1b[36m' // Cyan
  );

  // Wait a moment for bridge server to start
  await new Promise(resolve => setTimeout(resolve, 2000));

  // Start Python Neonize Bot
  neonizeBot = startProcess(
    'python',
    ['src/neonize/bot.py'],
    'Neonize Bot',
    '\x1b[33m' // Yellow
  );

  console.log('\n\x1b[0m=======================================================');
  console.log('  Both services started!');
  console.log('  Press Ctrl+C to stop all services');
  if (isService) {
    console.log('  Running as Windows Service - PC will not sleep');
  }
  console.log('=======================================================\n');

  // Handle graceful shutdown
  process.on('SIGINT', () => {
    console.log('\n\nShutting down all services...');
    allowWindowsSleep();
    if (qwenManager) qwenManager.kill('SIGINT');
    if (neonizeBot) neonizeBot.kill('SIGINT');
    process.exit(0);
  });

  process.on('SIGTERM', () => {
    console.log('\n\nShutting down all services...');
    allowWindowsSleep();
    if (qwenManager) qwenManager.kill('SIGTERM');
    if (neonizeBot) neonizeBot.kill('SIGTERM');
    process.exit(0);
  });
}

main().catch((error) => {
  console.error('Fatal error:', error);
  allowWindowsSleep();
  process.exit(1);
});
