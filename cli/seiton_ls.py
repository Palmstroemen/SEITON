# cli/seiton_ls.py
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
seiton ls - Intelligent File Lister
"""

import os
import shutil
import sys
import argparse
import time
from pathlib import Path
from typing import List, Dict, Optional, Any
import tempfile

sys.path.insert(0, str(Path(__file__).parent.parent))
from core.brand import COMMAND, META_DIR, NAME  # noqa: E402  (no dependencies of its own)

try:
    # Try to import the core
    from core.localBlueprintLayer import Blueprint
    from core.tags import read_tags, tag_list
    from core.xray import xray_listing
    from core.render import built_state
    HAS_CORE = True
except ImportError:
    HAS_CORE = False

def built_note(path: Path) -> str:
    """For a file SEITON built (seiton render): from what, and whether out of date."""
    state = built_state(path) if HAS_CORE else None
    if state is None:
        return ""
    try:
        source = state.source.relative_to(path.parent).as_posix()
    except ValueError:
        source = str(state.source)
    if state.lost:
        return f"   (built from {source}, which is gone)"
    return f"   (built from {source}{', out of date' if state.stale else ''})"


class Lister:
    def __init__(self, path: str) -> None:
        self.root = Path(path).resolve()
        if not self.root.exists():
            print(f"Error: Directory does not exist: {self.root}", file=sys.stderr)
            sys.exit(1)
        
        # Initialize SEITON API if available
        self.api = None
        self.in_project = False
        
        if HAS_CORE:
            try:
                self.api = Blueprint(self.root)
                self.in_project = True
            except (ValueError, ImportError):
                # Not a SEITON project or other error
                pass
    
    def is_embryo(self, name: str) -> bool:
        """Check whether a name is an embryo."""
        if not self.api or not self.in_project:
            return False
        
        try:
            # Convert to relative path for the API
            rel_path = str(Path(name).relative_to(self.root) if Path(name).is_absolute() else name)
            return self.api.is_embryo(rel_path)
        except:
            return False
    
    def get_embryos(self) -> List[str]:
        """Return all embryos in the current directory."""
        if not self.api or not self.in_project:
            return []
        
        try:
            rel_path = str(self.root.relative_to(self.api.project_root))
            return self.api.get_embryos_at(rel_path)
        except:
            return []
    
    def list_extended(self, color: bool = False) -> None:
        """
        Extended view with embryo information.
        
        Args:
            color: Use colored output
        """
        print(f"Directory: {self.root}")
        if self.in_project and self.api:
            print(f"Project: {self.api.project_root.name}")
            print(f"Template: {self.api.template_names[0] if self.api.template_names else 'None'}")
        print("-" * 60)
        
        try:
            items = sorted(self.root.iterdir())
        except PermissionError:
            print(f"Error: Cannot read directory {self.root}", file=sys.stderr)
            return
        
        for item in items:
            icon = "📁" if item.is_dir() else "📄"
            name = item.name + ("/" if item.is_dir() else "")
            
            # Check embryo status
            is_emb = self.is_embryo(item.name) if item.is_dir() else False
            
            if color and is_emb:
                # ANSI color for embryos
                print(f"\033[2;34m{icon} {name:<40} [embryo]\033[0m")
            elif is_emb:
                print(f"{icon} {name:<40} [embryo]")
            elif item.is_dir():
                print(f"{icon} {name:<40} [physical]")
            else:
                print(f"{icon} {name}{built_note(item)}")
        
        # Embryo summary
        embryos = self.get_embryos()
        if embryos:
            print(f"\nEmbryos in this directory ({len(embryos)}):")
            for embryo in sorted(embryos):
                print(f"  🥚 {embryo}")
        
        # Project info if available
        if self.in_project and self.api:
            total_embryos = sum(len(self.api.get_embryos_at(p)) 
                              for p in [""] + list(self.api.embryo_tree.keys()))
            print(f"\nProject has {total_embryos} total embryos available")

    def list_tags(self) -> None:
        """List entries with tags: a file's from its extended attributes, a folder's from its
        .seiton/myTags.md, as Scope shows them (CLI2)."""
        tags_found = False
        try:
            items = sorted(self.root.iterdir())
        except PermissionError:
            print(f"Error: Cannot read directory {self.root}", file=sys.stderr)
            return

        for item in items:
            if HAS_CORE and item.is_dir() and not item.is_symlink():
                tags = dict.fromkeys(tag_list(item / META_DIR / "myTags.md"))
            else:
                tags = read_tags(item) if HAS_CORE else {}
            if not tags:
                continue
            tags_found = True
            formatted = ", ".join(
                f"{key}={value}" if value is not None else key
                for key, value in tags.items()
            )
            print(f"{item.name}: {formatted}")

        if not tags_found:
            print("No tags found.")
    
    # Existing methods retained
    def list_normal(self) -> None:
        """Normal ls-like output."""
        try:
            items = sorted(self.root.iterdir())
            for item in items:
                if item.is_dir():
                    print(f"📁 {item.name}/")
                else:
                    print(f"📄 {item.name}{built_note(item)}")
        except PermissionError:
            print(f"Error: Cannot read directory {self.root}", file=sys.stderr)
    
    def list_potential(self) -> None:
        """Deprecated - kept for compatibility."""
        print("Note: % markers are deprecated. Use --extended instead.")
        self.list_extended()
    
    # Remaining existing methods
    def _get_all_files(self) -> List[Dict[str, Any]]:
        # ... existing implementation
        pass
    
    def list_recent(self, limit: int = 10, roentgen: bool = False) -> None:
        """The newest files below this folder, newest first, each with when it changed and
        where it lies (as an x-ray says it). Hidden folders and the settings folders are not
        looked into; symlinks are not followed."""
        found = []
        for folder, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                if name.startswith("."):
                    continue
                path = Path(folder) / name
                try:
                    if path.is_symlink():
                        continue
                    found.append((path.stat().st_mtime, path))
                except OSError:
                    continue
        found.sort(key=lambda item: item[0], reverse=True)
        for when, path in found[:max(0, int(limit))]:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(when))
            where = path.parent.relative_to(self.root).as_posix()
            place = f"   (in {where})" if where != "." else ""
            print(f"{stamp}  📄 {path.name}{place}")
    
    def list_roentgen(self, limit: Optional[int] = None) -> None:
        """
        X-ray view (core.xray): small folders are seen through while the listing fits
        limit lines - by default the terminal's height, like a window without scrollbar.
        Files seen through say where they lie.
        """
        budget = limit if limit else shutil.get_terminal_size().lines - 1  # one line for the prompt
        entries = xray_listing(self.root, budget)
        entries.sort(key=lambda e: (not e.path.is_dir() or bool(e.via), e.path.name.lower()))
        for entry in entries:
            if entry.via:
                print(f"📄 {entry.path.name}   (in {entry.via})")
            elif entry.path.is_dir():
                print(f"📁 {entry.path.name}/")
            else:
                print(f"📄 {entry.path.name}")
    
    def list_all(self) -> None:
        print("=" * 60)
        self.list_extended()
        print("-" * 60)
        self.list_recent(limit=5, roentgen=True)
        print("=" * 60)

def parse_arguments(args=None) -> argparse.Namespace:
    """Parse command line arguments."""
    if args is None:
        args = sys.argv[1:]  # Default: current command line
    
    parser = argparse.ArgumentParser(
        prog=f'{COMMAND} ls',
        description=f'{NAME} Intelligent File Lister'.strip(),
        epilog='Examples:\n'
               f'  {COMMAND} ls . --extended          # Show embryo status\n'
               f'  {COMMAND} ls ~/projects --recent=5 # 5 newest files\n'
               f'  {COMMAND} ls --all                 # Combined overview',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        'path',
        nargs='?',
        default='.',
        help='Directory to analyze (default: current directory)'
    )
    
    # Extended option
    parser.add_argument(
        '--extended', '-e',
        action='store_true',
        help='Extended view with embryo information'
    )
    
    parser.add_argument(
        '--color', '-c',
        action='store_true',
        help='Colored output (embryos in light blue)'
    )
    
    # Existing options
    parser.add_argument(
        '--potential',
        action='store_true',
        help='[Deprecated] Show potential folders'
    )
    
    parser.add_argument(
        '--recent',
        nargs='?',
        const=10,
        type=int,
        metavar='N',
        help='Show N newest files (default: 10)'
    )
    
    parser.add_argument(
        '--roentgen',
        nargs='?',
        const=0,
        type=int,
        metavar='N',
        help='X-ray view: see through small folders while N lines suffice (default: terminal height)'
    )
    
    parser.add_argument(
        '--all',
        action='store_true',
        help='Show combined overview with all view types'
    )
    
    parser.add_argument(
        '--tags',
        action='store_true',
        help='Show tags (from filesystem metadata)'
    )

    parser.add_argument(
        '--version',
        action='version',
        version=f'{COMMAND} ls 0.2.0 ({NAME} Prototype)'
    )
    
    return parser.parse_args(args)


def main(argv=None) -> None:
    """Main entry point."""
    try:
        args = parse_arguments(argv)
        lister = Lister(args.path)
        
        # Dispatch to the selected view
        if args.extended or args.potential:
            lister.list_extended(color=args.color)
        elif args.tags:
            lister.list_tags()
        elif args.recent is not None:
            lister.list_recent(limit=args.recent)
        elif args.roentgen is not None:
            lister.list_roentgen(limit=args.roentgen)
        elif args.all:
            lister.list_all()
        else:
            lister.list_normal()
            
    except FileNotFoundError as e:
        print(f"Error: Directory not found - {e}", file=sys.stderr)
        sys.exit(1)
    except PermissionError as e:
        print(f"Error: Permission denied - {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
