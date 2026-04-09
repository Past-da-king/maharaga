/**
 * Maharaga Windows Service Uninstaller
 * 
 * This script removes the Maharaga WhatsApp bot Windows Service.
 * 
 * Usage: node uninstall-service.js
 * Note: Must be run as Administrator
 */

const Service = require('node-windows').Service;
const path = require('path');

// Create service configuration (must match install-service.js)
const service = new Service({
  name: 'MaharagaBot',
  description: 'Maharaga - WhatsApp + Qwen AI Bridge Bot. Runs 24/7 as a Windows Service.',
  script: path.join(__dirname, 'start.js'),
  workingDirectory: __dirname,
  execPath: process.execPath
});

// Listen for 'uninstall' event
service.on('uninstall', () => {
  console.log('Service uninstalled successfully!');
  console.log('');
  console.log('The MaharagaBot Windows Service has been removed.');
  console.log('');
  console.log('Cleanup checklist:');
  console.log('1. Service removed from Windows Services');
  console.log('2. Check logs/ directory for old log files (safe to delete)');
  console.log('3. WhatsApp session files remain in .neonize/ (safe to keep)');
  console.log('4. Memory/conversation data remains in memory/ (safe to keep)');
  console.log('');
  console.log('To reinstall: node install-service.js');
});

service.on('alreadyuninstalled', () => {
  console.log('Service "MaharagaBot" is not installed.');
  console.log('');
  console.log('No action needed. The service does not exist.');
  console.log('');
  console.log('To install: node install-service.js');
});

service.on('error', (err) => {
  console.error('Service uninstall error:', err.message);
  console.error('');
  console.error('Troubleshooting:');
  console.error('1. Ensure you ran this script as Administrator');
  console.error('2. Check if service is running: sc query MaharagaBot');
  console.error('3. Stop service first: net stop MaharagaBot');
  console.error('4. Try uninstall again: node uninstall-service.js');
  process.exit(1);
});

// Check for Administrator privileges
function isAdministrator() {
  try {
    const { execSync } = require('child_process');
    execSync('net session', { stdio: 'ignore' });
    return true;
  } catch (error) {
    return false;
  }
}

// Main uninstallation logic
console.log('Maharaga Windows Service Uninstaller');
console.log('=======================================');
console.log('');

if (!isAdministrator()) {
  console.error('ERROR: This script must be run as Administrator!');
  console.error('');
  console.error('How to run as Administrator:');
  console.error('1. Open Command Prompt or PowerShell as Administrator');
  console.error('   (Right-click -> "Run as administrator")');
  console.error('2. Navigate to this directory:');
  console.error(`   cd "${__dirname}"`);
  console.error('3. Run: node uninstall-service.js');
  console.error('');
  console.error('Alternatively, run this script from an Administrator terminal.');
  process.exit(1);
}

console.log('Running with Administrator privileges');
console.log('');
console.log('Removing Maharaga Windows Service...');
console.log('');

// Uninstall the service
service.uninstall();
