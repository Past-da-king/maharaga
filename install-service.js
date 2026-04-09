/**
 * Maharaga Windows Service Installer
 * 
 * This script installs the Maharaga WhatsApp bot as a Windows Service.
 * The service will:
 * - Auto-start on Windows boot
 * - Run in the background (no console window)
 * - Prevent Windows sleep/hibernate while running
 * - Auto-restart on crashes
 * 
 * Usage: node install-service.js
 * Note: Must be run as Administrator
 */

const Service = require('node-windows').Service;
const path = require('path');

// Create service configuration
const service = new Service({
  name: 'MaharagaBot',
  description: 'Maharaga - WhatsApp + Qwen AI Bridge Bot. Runs 24/7 as a Windows Service.',
  script: path.join(__dirname, 'start.js'),
  workingDirectory: __dirname,
  
  // Node.js executable path (uses current Node installation)
  execPath: process.execPath,
  
  // Service arguments
  args: ['--service'],
  
  // Wait for service to be ready before marking as started
  wait: 1, // Wait 1 second before first restart attempt
  
  // Maximum restart attempts within 1 hour (0 = unlimited)
  maxRestarts: 0,
  
  // Time window for maxRestarts (in milliseconds) - 1 hour
  maxRestartWindow: 3600000,
  
  // Recovery options
  recovery: {
    // Restart service on failure
    restart: true,
    // Wait 5 seconds before restarting
    delay: 5,
    // Reset failure count after 1 hour of successful running
    reset: 3600
  },
  
  // Environment variables (inherit from .env)
  env: {
    name: 'NODE_ENV',
    value: 'production'
  },
  
  // Logging configuration
  logPath: path.join(__dirname, 'logs'),
  logMode: 'rotate'
});

// Listen for 'install' event
service.on('install', () => {
  console.log('Service installed successfully!');
  console.log('');
  console.log('Service Name: MaharagaBot');
  console.log(`Working Directory: ${__dirname}`);
  console.log('');
  console.log('Next Steps:');
  console.log('1. Open Windows Services (services.msc)');
  console.log('2. Find "MaharagaBot" in the list');
  console.log('3. Right-click -> Properties -> Set startup type to "Automatic"');
  console.log('4. Click "Start" to begin running the service');
  console.log('');
  console.log('Or use these commands:');
  console.log('   Start:   net start MaharagaBot');
  console.log('   Stop:    net stop MaharagaBot');
  console.log('   Status:  sc query MaharagaBot');
  console.log('');
  console.log('IMPORTANT: This service requires Administrator privileges to install.');
  console.log('   If installation failed, re-run this script as Administrator.');
  console.log('');
  console.log('Logs are available in: logs/ directory');
  
  // Auto-start the service after installation
  console.log('');
  console.log('Starting service automatically...');
  service.start();
});

service.on('alreadyinstalled', () => {
  console.log('Service "MaharagaBot" is already installed.');
  console.log('');
  console.log('To reinstall:');
  console.log('1. Run: node uninstall-service.js');
  console.log('2. Run: node install-service.js');
  console.log('');
  console.log('To check status: sc query MaharagaBot');
});

service.on('start', () => {
  console.log('Service started successfully!');
  console.log('');
  console.log('Maharaga bot is now running 24/7 as a Windows Service.');
  console.log('Your PC will not sleep/hibernate while this service is active.');
  console.log('');
  console.log('Monitor the bot:');
  console.log('   - WhatsApp: Send a message to test');
  console.log('   - Logs: Check logs/ directory');
  console.log('   - Status: sc query MaharagaBot');
});

service.on('error', (err) => {
  console.error('Service error:', err.message);
  console.error('');
  console.error('Troubleshooting:');
  console.error('1. Ensure you ran this script as Administrator');
  console.error('2. Check logs/ directory for detailed error logs');
  console.error('3. Verify all dependencies are installed: npm install');
  console.error('4. Check .env file is properly configured');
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

// Main installation logic
console.log('Maharaga Windows Service Installer');
console.log('=====================================');
console.log('');

if (!isAdministrator()) {
  console.error('ERROR: This script must be run as Administrator!');
  console.error('');
  console.error('How to run as Administrator:');
  console.error('1. Open Command Prompt or PowerShell as Administrator');
  console.error('   (Right-click -> "Run as administrator")');
  console.error('2. Navigate to this directory:');
  console.error(`   cd "${__dirname}"`);
  console.error('3. Run: node install-service.js');
  console.error('');
  console.error('Alternatively, run this script from an Administrator terminal.');
  process.exit(1);
}

console.log('Running with Administrator privileges');
console.log('');
console.log('Installing Maharaga as a Windows Service...');
console.log('');

// Install the service
service.install();
