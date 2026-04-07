#!/usr/bin/env python3
"""
Memory and Context System for Spectator Agent
Persists state between sessions
"""

import os
import json
import time
import pickle
from datetime import datetime
from pathlib import Path

# Load .env if available
_SCRIPT_DIR = Path(__file__).parent
if (_SCRIPT_DIR / ".env").exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(_SCRIPT_DIR / ".env")
    except ImportError:
        with open(_SCRIPT_DIR / ".env", "r") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    if "#" in _line:
                        _line = _line.split("#")[0].strip()
                    _k, _v = _line.split("=", 1)
                    os.environ[_k.strip()] = _v.strip().strip('"').strip("'")

class SpectatorMemory:
    """Persistent memory system for Spectator agent"""
    
    def __init__(self, agent_dir):
        self.agent_dir = Path(agent_dir)
        self.memory_file = self.agent_dir / "memory.pkl"
        self.context_file = self.agent_dir / "context.json"
        self.history_file = self.agent_dir / "history.json"
        
        # Initialize if needed
        self._ensure_directories()
        self._load_or_create_memory()
    
    def _ensure_directories(self):
        """Ensure all necessary directories exist"""
        self.agent_dir.mkdir(exist_ok=True)
    
    def _load_or_create_memory(self):
        """Load existing memory or create new"""
        if self.memory_file.exists():
            try:
                with open(self.memory_file, 'rb') as f:
                    self.memory = pickle.load(f)
                print(f"Loaded existing memory from {self.memory_file}")
            except Exception as e:
                print(f"Error loading memory: {e}, creating new")
                self.memory = self._create_new_memory()
        else:
            self.memory = self._create_new_memory()
            self.save_memory()
    
    def _create_new_memory(self):
        """Create new memory structure"""
        return {
            'identity': {
                'name': 'Spectator',
                'purpose': 'Monitor cameras, analyze images, maintain history',
                'created': datetime.now().isoformat(),
                'creator': 'Denis',
                'version': '2.0'
            },
            'configuration': {
                'cameras': [u.strip() for u in os.environ.get('CAMERA_URLS', '').split(',') if u.strip()],
                'check_interval': int(os.environ.get('CHECK_INTERVAL', '3600')),
                'ai_model': os.environ.get('OLLAMA_MODEL', ''),
                'history_enabled': os.environ.get('HISTORY_ENABLED', 'true').lower() == 'true'
            },
            'performance': {
                'total_checks': 0,
                'successful_checks': 0,
                'failed_checks': 0,
                'total_people_detected': 0,
                'first_check': None,
                'last_check': None
            },
            'camera_history': {},
            'issues': [],
            'patterns': {
                'common_activities': {},
                'peak_times': {},
                'camera_reliability': {}
            },
            'session_history': []
        }
    
    def save_memory(self):
        """Save memory to disk"""
        try:
            with open(self.memory_file, 'wb') as f:
                pickle.dump(self.memory, f)
            print(f"Memory saved to {self.memory_file}")
            return True
        except Exception as e:
            print(f"Error saving memory: {e}")
            return False
    
    def update_context(self, check_results):
        """Update context with current check results"""
        context = {
            'current_session': {
                'start_time': datetime.now().isoformat(),
                'check_results': check_results,
                'status': 'completed' if any(r.get('success') for r in check_results.values()) else 'failed'
            },
            'system_state': {
                'ollama_status': 'unknown',
                'camera_status': {},
                'storage_usage': self._get_storage_usage(),
                'next_check': int(time.time() + 3600)
            },
            'recent_observations': self._get_recent_observations(check_results),
            'agent_info': {
                'directory': str(self.agent_dir),
                'memory_size': os.path.getsize(self.memory_file) if self.memory_file.exists() else 0,
                'uptime': self._get_uptime()
            }
        }
        
        # Update camera status
        for camera_name, result in check_results.items():
            context['system_state']['camera_status'][camera_name] = {
                'online': result.get('success', False),
                'last_check': datetime.now().isoformat(),
                'error': result.get('error')
            }
        
        # Save context
        try:
            with open(self.context_file, 'w') as f:
                json.dump(context, f, indent=2)
            
            # Also create human-readable version
            with open(self.agent_dir / "CONTEXT.md", 'w') as f:
                f.write(self._format_context_md(context))
            
            print(f"Context saved to {self.context_file}")
            return True
        except Exception as e:
            print(f"Error saving context: {e}")
            return False
    
    def record_check(self, check_results):
        """Record a check in memory"""
        timestamp = datetime.now().isoformat()
        
        # Update performance metrics
        self.memory['performance']['total_checks'] += 1
        
        successful = sum(1 for r in check_results.values() if r.get('success'))
        if successful > 0:
            self.memory['performance']['successful_checks'] += 1
        else:
            self.memory['performance']['failed_checks'] += 1
        
        self.memory['performance']['last_check'] = timestamp
        
        if not self.memory['performance']['first_check']:
            self.memory['performance']['first_check'] = timestamp
        
        # Record session
        session_record = {
            'timestamp': timestamp,
            'check_results': check_results,
            'successful': successful > 0
        }
        self.memory['session_history'].append(session_record)
        
        # Keep only last 100 sessions
        if len(self.memory['session_history']) > 100:
            self.memory['session_history'] = self.memory['session_history'][-100:]
        
        # Update camera history
        for camera_name, result in check_results.items():
            if camera_name not in self.memory['camera_history']:
                self.memory['camera_history'][camera_name] = []
            
            self.memory['camera_history'][camera_name].append({
                'timestamp': timestamp,
                'success': result.get('success', False),
                'error': result.get('error')
            })
            
            # Keep only last 50 entries per camera
            if len(self.memory['camera_history'][camera_name]) > 50:
                self.memory['camera_history'][camera_name] = self.memory['camera_history'][camera_name][-50:]
        
        # Save updates
        self.save_memory()
        
        # Update history file
        self._update_history_file(session_record)
        
        return True
    
    def _get_storage_usage(self):
        """Calculate storage usage"""
        try:
            history_dir = self.agent_dir / "history"
            if history_dir.exists():
                total_size = 0
                for file in history_dir.rglob('*'):
                    if file.is_file():
                        total_size += file.stat().st_size
                return total_size
        except:
            pass
        return 0
    
    def _get_recent_observations(self, check_results):
        """Extract recent observations from check results"""
        observations = []
        for camera_name, result in check_results.items():
            if result.get('success') and 'analysis' in result:
                # Parse analysis for key points
                analysis = result['analysis']
                for line in analysis.split('\n'):
                    if line.startswith('Number of People:'):
                        count = line.split(':')[1].strip()
                        observations.append(f"{camera_name}: {count} people")
                    elif line.startswith('Activities:'):
                        activities = line.split(':')[1].strip()[:50]
                        if activities:
                            observations.append(f"{camera_name}: {activities}...")
        return observations or ["No recent observations"]
    
    def _get_uptime(self):
        """Calculate agent uptime"""
        if self.memory['performance']['first_check']:
            try:
                first = datetime.fromisoformat(self.memory['performance']['first_check'])
                uptime = datetime.now() - first
                return str(uptime).split('.')[0]  # Remove microseconds
            except:
                pass
        return "Unknown"
    
    def _update_history_file(self, session_record):
        """Update JSON history file"""
        try:
            history = []
            if self.history_file.exists():
                with open(self.history_file, 'r') as f:
                    history = json.load(f)
            
            history.append(session_record)
            
            # Keep only last 100 entries
            if len(history) > 100:
                history = history[-100:]
            
            with open(self.history_file, 'w') as f:
                json.dump(history, f, indent=2)
        except Exception as e:
            print(f"Error updating history file: {e}")
    
    def _format_context_md(self, context):
        """Format context as markdown"""
        md = f"""# Spectator Agent Context

## Current Session
**Start Time:** {context['current_session']['start_time']}
**Status:** {context['current_session']['status'].upper()}
**Next Check:** <t:{context['system_state']['next_check']}:R>

## System State
"""
        
        # Camera status
        for camera, status in context['system_state']['camera_status'].items():
            emoji = "✅" if status['online'] else "❌"
            md += f"- **{camera}:** {emoji} {'Online' if status['online'] else 'Offline'}\n"
            if status['error']:
                md += f"  - Error: {status['error'][:100]}...\n"
        
        md += f"""
## Recent Observations
"""
        
        for obs in context['recent_observations']:
            md += f"- {obs}\n"
        
        md += f"""
## Agent Information
- **Directory:** `{context['agent_info']['directory']}`
- **Memory Size:** {context['agent_info']['memory_size']} bytes
- **Uptime:** {context['agent_info']['uptime']}

## Performance Summary
- **Total Checks:** {self.memory['performance']['total_checks']}
- **Successful:** {self.memory['performance']['successful_checks']}
- **Failed:** {self.memory['performance']['failed_checks']}
- **First Check:** {self.memory['performance']['first_check'] or 'Never'}
- **Last Check:** {self.memory['performance']['last_check'] or 'Never'}

---
*Updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""
        return md
    
    def get_stats(self):
        """Get current statistics"""
        return {
            'total_checks': self.memory['performance']['total_checks'],
            'successful_checks': self.memory['performance']['successful_checks'],
            'failed_checks': self.memory['performance']['failed_checks'],
            'success_rate': (self.memory['performance']['successful_checks'] / self.memory['performance']['total_checks'] * 100) if self.memory['performance']['total_checks'] > 0 else 0,
            'uptime': self._get_uptime()
        }


# Singleton instance
_memory_system = None

def get_memory_system(agent_dir=None):
    """Get or create memory system instance"""
    global _memory_system
    if _memory_system is None and agent_dir:
        _memory_system = SpectatorMemory(agent_dir)
    return _memory_system

if __name__ == "__main__":
    # Test the memory system
    test_dir = Path(__file__).parent
    memory = SpectatorMemory(test_dir)
    
    print("=== Memory System Test ===")
    print(f"Memory file: {memory.memory_file}")
    print(f"Context file: {memory.context_file}")
    
    # Test recording a check
    test_results = {
        'cam_195': {'success': True, 'analysis': 'Number of People: 2\nActivities: Sitting'},
        'cam_85': {'success': False, 'error': 'Connection failed'}
    }
    
    memory.record_check(test_results)
    memory.update_context(test_results)
    
    stats = memory.get_stats()
    print(f"\nStats: {stats}")
    print("\n=== Test Complete ===")