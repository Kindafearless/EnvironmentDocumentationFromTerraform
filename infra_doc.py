#!/usr/bin/env python3
"""
Infrastructure Documentation Generator

Scans multiple git repositories containing Terraform and Ansible code,
analyzes the infrastructure definitions, and generates comprehensive
documentation in Markdown with Mermaid diagrams.

Usage:
    python infra_doc.py /path/to/repo1 /path/to/repo2 --output docs/
    python infra_doc.py --config repos.yaml --output docs/
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
import yaml


# ============================================================================
# Data Classes for Infrastructure Components
# ============================================================================

@dataclass
class TerraformResource:
    """Represents a Terraform resource."""
    resource_type: str
    name: str
    provider: str
    attributes: Dict[str, Any] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    file_path: str = ""
    line_number: int = 0


@dataclass
class TerraformModule:
    """Represents a Terraform module call."""
    name: str
    source: str
    version: Optional[str] = None
    inputs: Dict[str, Any] = field(default_factory=dict)
    file_path: str = ""


@dataclass
class TerraformVariable:
    """Represents a Terraform variable."""
    name: str
    var_type: str = "any"
    default: Any = None
    description: str = ""
    sensitive: bool = False
    file_path: str = ""


@dataclass
class TerraformOutput:
    """Represents a Terraform output."""
    name: str
    value: str = ""
    description: str = ""
    sensitive: bool = False
    file_path: str = ""


@dataclass
class TerraformProvider:
    """Represents a Terraform provider configuration."""
    name: str
    alias: Optional[str] = None
    version: Optional[str] = None
    config: Dict[str, Any] = field(default_factory=dict)
    file_path: str = ""


@dataclass
class TerraformDataSource:
    """Represents a Terraform data source."""
    data_type: str
    name: str
    provider: str
    attributes: Dict[str, Any] = field(default_factory=dict)
    file_path: str = ""


@dataclass
class AnsiblePlaybook:
    """Represents an Ansible playbook."""
    name: str
    hosts: str
    file_path: str
    roles: List[str] = field(default_factory=list)
    tasks: List[Dict[str, Any]] = field(default_factory=list)
    handlers: List[Dict[str, Any]] = field(default_factory=list)
    vars: Dict[str, Any] = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)


@dataclass
class AnsibleRole:
    """Represents an Ansible role."""
    name: str
    path: str
    tasks: List[Dict[str, Any]] = field(default_factory=list)
    handlers: List[Dict[str, Any]] = field(default_factory=list)
    vars: Dict[str, Any] = field(default_factory=dict)
    defaults: Dict[str, Any] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    templates: List[str] = field(default_factory=list)
    files: List[str] = field(default_factory=list)


@dataclass
class AnsibleInventory:
    """Represents an Ansible inventory."""
    name: str
    file_path: str
    groups: Dict[str, List[str]] = field(default_factory=dict)
    host_vars: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    group_vars: Dict[str, Dict[str, Any]] = field(default_factory=dict)


@dataclass
class RepositoryAnalysis:
    """Complete analysis of a single repository."""
    name: str
    path: str
    # Terraform components
    resources: List[TerraformResource] = field(default_factory=list)
    modules: List[TerraformModule] = field(default_factory=list)
    variables: List[TerraformVariable] = field(default_factory=list)
    outputs: List[TerraformOutput] = field(default_factory=list)
    providers: List[TerraformProvider] = field(default_factory=list)
    data_sources: List[TerraformDataSource] = field(default_factory=list)
    # Ansible components
    playbooks: List[AnsiblePlaybook] = field(default_factory=list)
    roles: List[AnsibleRole] = field(default_factory=list)
    inventories: List[AnsibleInventory] = field(default_factory=list)


# ============================================================================
# Terraform Parser
# ============================================================================

class TerraformParser:
    """Parses Terraform HCL files."""

    def __init__(self):
        self.resources: List[TerraformResource] = []
        self.modules: List[TerraformModule] = []
        self.variables: List[TerraformVariable] = []
        self.outputs: List[TerraformOutput] = []
        self.providers: List[TerraformProvider] = []
        self.data_sources: List[TerraformDataSource] = []

    def parse_directory(self, directory: Path) -> None:
        """Parse all Terraform files in a directory."""
        for tf_file in directory.rglob("*.tf"):
            # Skip .terraform directory
            if ".terraform" in str(tf_file):
                continue
            self.parse_file(tf_file)

    def parse_file(self, file_path: Path) -> None:
        """Parse a single Terraform file using regex patterns."""
        try:
            content = file_path.read_text(encoding='utf-8')
        except Exception as e:
            print(f"Warning: Could not read {file_path}: {e}", file=sys.stderr)
            return

        self._parse_resources(content, str(file_path))
        self._parse_modules(content, str(file_path))
        self._parse_variables(content, str(file_path))
        self._parse_outputs(content, str(file_path))
        self._parse_providers(content, str(file_path))
        self._parse_data_sources(content, str(file_path))

    def _parse_resources(self, content: str, file_path: str) -> None:
        """Extract resource blocks from Terraform content."""
        # Match: resource "type" "name" { ... }
        pattern = r'resource\s+"([^"]+)"\s+"([^"]+)"\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'

        for match in re.finditer(pattern, content, re.MULTILINE | re.DOTALL):
            resource_type = match.group(1)
            name = match.group(2)
            block_content = match.group(3)

            # Extract provider from resource type (e.g., aws_instance -> aws)
            provider = resource_type.split("_")[0] if "_" in resource_type else resource_type

            # Find dependencies
            dependencies = self._extract_dependencies(block_content)

            # Extract key attributes
            attributes = self._extract_attributes(block_content)

            # Calculate line number
            line_number = content[:match.start()].count('\n') + 1

            self.resources.append(TerraformResource(
                resource_type=resource_type,
                name=name,
                provider=provider,
                attributes=attributes,
                dependencies=dependencies,
                file_path=file_path,
                line_number=line_number
            ))

    def _parse_modules(self, content: str, file_path: str) -> None:
        """Extract module blocks from Terraform content."""
        pattern = r'module\s+"([^"]+)"\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'

        for match in re.finditer(pattern, content, re.MULTILINE | re.DOTALL):
            name = match.group(1)
            block_content = match.group(2)

            # Extract source
            source_match = re.search(r'source\s*=\s*"([^"]+)"', block_content)
            source = source_match.group(1) if source_match else "unknown"

            # Extract version
            version_match = re.search(r'version\s*=\s*"([^"]+)"', block_content)
            version = version_match.group(1) if version_match else None

            # Extract inputs
            inputs = self._extract_attributes(block_content)
            inputs.pop('source', None)
            inputs.pop('version', None)

            self.modules.append(TerraformModule(
                name=name,
                source=source,
                version=version,
                inputs=inputs,
                file_path=file_path
            ))

    def _parse_variables(self, content: str, file_path: str) -> None:
        """Extract variable blocks from Terraform content."""
        pattern = r'variable\s+"([^"]+)"\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'

        for match in re.finditer(pattern, content, re.MULTILINE | re.DOTALL):
            name = match.group(1)
            block_content = match.group(2)

            # Extract type
            type_match = re.search(r'type\s*=\s*(\S+)', block_content)
            var_type = type_match.group(1) if type_match else "any"

            # Extract description
            desc_match = re.search(r'description\s*=\s*"([^"]*)"', block_content)
            description = desc_match.group(1) if desc_match else ""

            # Extract default
            default_match = re.search(r'default\s*=\s*(.+?)(?:\n|$)', block_content)
            default = default_match.group(1).strip() if default_match else None

            # Check sensitive
            sensitive = 'sensitive' in block_content and 'true' in block_content

            self.variables.append(TerraformVariable(
                name=name,
                var_type=var_type,
                default=default,
                description=description,
                sensitive=sensitive,
                file_path=file_path
            ))

    def _parse_outputs(self, content: str, file_path: str) -> None:
        """Extract output blocks from Terraform content."""
        pattern = r'output\s+"([^"]+)"\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'

        for match in re.finditer(pattern, content, re.MULTILINE | re.DOTALL):
            name = match.group(1)
            block_content = match.group(2)

            # Extract value
            value_match = re.search(r'value\s*=\s*(.+?)(?:\n|$)', block_content)
            value = value_match.group(1).strip() if value_match else ""

            # Extract description
            desc_match = re.search(r'description\s*=\s*"([^"]*)"', block_content)
            description = desc_match.group(1) if desc_match else ""

            # Check sensitive
            sensitive = 'sensitive' in block_content and 'true' in block_content

            self.outputs.append(TerraformOutput(
                name=name,
                value=value,
                description=description,
                sensitive=sensitive,
                file_path=file_path
            ))

    def _parse_providers(self, content: str, file_path: str) -> None:
        """Extract provider blocks from Terraform content."""
        # Provider configuration blocks
        pattern = r'provider\s+"([^"]+)"\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'

        for match in re.finditer(pattern, content, re.MULTILINE | re.DOTALL):
            name = match.group(1)
            block_content = match.group(2)

            # Extract alias
            alias_match = re.search(r'alias\s*=\s*"([^"]+)"', block_content)
            alias = alias_match.group(1) if alias_match else None

            # Extract config
            config = self._extract_attributes(block_content)

            self.providers.append(TerraformProvider(
                name=name,
                alias=alias,
                config=config,
                file_path=file_path
            ))

        # Required providers in terraform block
        req_pattern = r'required_providers\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'
        req_match = re.search(req_pattern, content, re.MULTILINE | re.DOTALL)
        if req_match:
            req_content = req_match.group(1)
            # Extract provider requirements
            prov_pattern = r'(\w+)\s*=\s*\{([^}]+)\}'
            for prov_match in re.finditer(prov_pattern, req_content):
                prov_name = prov_match.group(1)
                prov_config = prov_match.group(2)

                version_match = re.search(r'version\s*=\s*"([^"]+)"', prov_config)
                version = version_match.group(1) if version_match else None

                # Check if we already have this provider
                existing = next((p for p in self.providers if p.name == prov_name), None)
                if existing:
                    existing.version = version
                else:
                    self.providers.append(TerraformProvider(
                        name=prov_name,
                        version=version,
                        file_path=file_path
                    ))

    def _parse_data_sources(self, content: str, file_path: str) -> None:
        """Extract data source blocks from Terraform content."""
        pattern = r'data\s+"([^"]+)"\s+"([^"]+)"\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}'

        for match in re.finditer(pattern, content, re.MULTILINE | re.DOTALL):
            data_type = match.group(1)
            name = match.group(2)
            block_content = match.group(3)

            provider = data_type.split("_")[0] if "_" in data_type else data_type
            attributes = self._extract_attributes(block_content)

            self.data_sources.append(TerraformDataSource(
                data_type=data_type,
                name=name,
                provider=provider,
                attributes=attributes,
                file_path=file_path
            ))

    def _extract_dependencies(self, content: str) -> List[str]:
        """Extract resource dependencies from block content."""
        dependencies = []

        # Find explicit depends_on
        depends_match = re.search(r'depends_on\s*=\s*\[([^\]]+)\]', content)
        if depends_match:
            deps = depends_match.group(1)
            dependencies.extend(re.findall(r'[\w_]+\.[\w_]+', deps))

        # Find implicit dependencies (references to other resources)
        refs = re.findall(r'(?:aws|google|azurerm|kubernetes|helm|null|local|random)_\w+\.\w+', content)
        dependencies.extend(refs)

        # Find module references
        module_refs = re.findall(r'module\.[\w_]+', content)
        dependencies.extend(module_refs)

        return list(set(dependencies))

    def _extract_attributes(self, content: str) -> Dict[str, Any]:
        """Extract key-value attributes from block content."""
        attributes = {}

        # Simple key = value patterns
        simple_pattern = r'(\w+)\s*=\s*"([^"]*)"'
        for match in re.finditer(simple_pattern, content):
            attributes[match.group(1)] = match.group(2)

        # Boolean and number values
        bool_pattern = r'(\w+)\s*=\s*(true|false|\d+)'
        for match in re.finditer(bool_pattern, content):
            key = match.group(1)
            if key not in attributes:
                value = match.group(2)
                if value in ('true', 'false'):
                    attributes[key] = value == 'true'
                else:
                    attributes[key] = int(value)

        return attributes


# ============================================================================
# Ansible Parser
# ============================================================================

class AnsibleParser:
    """Parses Ansible YAML files."""

    def __init__(self):
        self.playbooks: List[AnsiblePlaybook] = []
        self.roles: List[AnsibleRole] = []
        self.inventories: List[AnsibleInventory] = []

    def parse_directory(self, directory: Path) -> None:
        """Parse all Ansible files in a directory."""
        # Find playbooks
        self._find_playbooks(directory)

        # Find roles
        self._find_roles(directory)

        # Find inventories
        self._find_inventories(directory)

    def _find_playbooks(self, directory: Path) -> None:
        """Find and parse Ansible playbooks."""
        for yaml_file in directory.rglob("*.yml"):
            if self._is_playbook(yaml_file):
                self._parse_playbook(yaml_file)

        for yaml_file in directory.rglob("*.yaml"):
            if self._is_playbook(yaml_file):
                self._parse_playbook(yaml_file)

    def _is_playbook(self, file_path: Path) -> bool:
        """Check if a YAML file is likely a playbook."""
        # Skip files in roles directory (tasks, handlers, etc.)
        parts = file_path.parts
        if 'roles' in parts:
            idx = parts.index('roles')
            if len(parts) > idx + 2:  # Inside a role subdirectory
                return False

        # Skip inventory files
        if 'inventory' in str(file_path).lower() or 'hosts' in file_path.name.lower():
            return False

        # Skip var files
        if 'vars' in parts or 'defaults' in parts or 'group_vars' in parts or 'host_vars' in parts:
            return False

        try:
            content = yaml.safe_load(file_path.read_text(encoding='utf-8'))
            if isinstance(content, list) and len(content) > 0:
                first_item = content[0]
                if isinstance(first_item, dict):
                    # Playbooks typically have 'hosts' or 'import_playbook'
                    return 'hosts' in first_item or 'import_playbook' in first_item
        except:
            pass

        return False

    def _parse_playbook(self, file_path: Path) -> None:
        """Parse an Ansible playbook file."""
        try:
            content = yaml.safe_load(file_path.read_text(encoding='utf-8'))
        except Exception as e:
            print(f"Warning: Could not parse {file_path}: {e}", file=sys.stderr)
            return

        if not isinstance(content, list):
            return

        for play in content:
            if not isinstance(play, dict):
                continue

            if 'import_playbook' in play:
                continue  # Skip import statements

            hosts = play.get('hosts', 'all')
            name = play.get('name', f"Play for {hosts}")

            # Extract roles
            roles = []
            for role in play.get('roles', []):
                if isinstance(role, str):
                    roles.append(role)
                elif isinstance(role, dict):
                    roles.append(role.get('role', role.get('name', 'unknown')))

            # Extract tasks
            tasks = play.get('tasks', [])
            pre_tasks = play.get('pre_tasks', [])
            post_tasks = play.get('post_tasks', [])
            all_tasks = pre_tasks + tasks + post_tasks

            # Extract handlers
            handlers = play.get('handlers', [])

            # Extract vars
            vars_dict = play.get('vars', {})

            # Extract tags
            tags = []
            for task in all_tasks:
                if isinstance(task, dict) and 'tags' in task:
                    task_tags = task['tags']
                    if isinstance(task_tags, list):
                        tags.extend(task_tags)
                    else:
                        tags.append(task_tags)

            self.playbooks.append(AnsiblePlaybook(
                name=name,
                hosts=hosts,
                file_path=str(file_path),
                roles=roles,
                tasks=all_tasks,
                handlers=handlers,
                vars=vars_dict,
                tags=list(set(tags))
            ))

    def _find_roles(self, directory: Path) -> None:
        """Find and parse Ansible roles."""
        # Look for roles directory
        roles_dirs = list(directory.rglob("roles"))

        for roles_dir in roles_dirs:
            if not roles_dir.is_dir():
                continue

            for role_path in roles_dir.iterdir():
                if role_path.is_dir() and not role_path.name.startswith('.'):
                    self._parse_role(role_path)

    def _parse_role(self, role_path: Path) -> None:
        """Parse an Ansible role directory."""
        role_name = role_path.name

        tasks = []
        handlers = []
        vars_dict = {}
        defaults = {}
        dependencies = []
        templates = []
        files = []

        # Parse tasks
        tasks_main = role_path / "tasks" / "main.yml"
        if tasks_main.exists():
            try:
                content = yaml.safe_load(tasks_main.read_text(encoding='utf-8'))
                if isinstance(content, list):
                    tasks = content
            except:
                pass

        # Parse handlers
        handlers_main = role_path / "handlers" / "main.yml"
        if handlers_main.exists():
            try:
                content = yaml.safe_load(handlers_main.read_text(encoding='utf-8'))
                if isinstance(content, list):
                    handlers = content
            except:
                pass

        # Parse vars
        vars_main = role_path / "vars" / "main.yml"
        if vars_main.exists():
            try:
                content = yaml.safe_load(vars_main.read_text(encoding='utf-8'))
                if isinstance(content, dict):
                    vars_dict = content
            except:
                pass

        # Parse defaults
        defaults_main = role_path / "defaults" / "main.yml"
        if defaults_main.exists():
            try:
                content = yaml.safe_load(defaults_main.read_text(encoding='utf-8'))
                if isinstance(content, dict):
                    defaults = content
            except:
                pass

        # Parse meta for dependencies
        meta_main = role_path / "meta" / "main.yml"
        if meta_main.exists():
            try:
                content = yaml.safe_load(meta_main.read_text(encoding='utf-8'))
                if isinstance(content, dict):
                    deps = content.get('dependencies', [])
                    for dep in deps:
                        if isinstance(dep, str):
                            dependencies.append(dep)
                        elif isinstance(dep, dict):
                            dependencies.append(dep.get('role', dep.get('name', 'unknown')))
            except:
                pass

        # Find templates
        templates_dir = role_path / "templates"
        if templates_dir.exists():
            templates = [f.name for f in templates_dir.rglob("*") if f.is_file()]

        # Find files
        files_dir = role_path / "files"
        if files_dir.exists():
            files = [f.name for f in files_dir.rglob("*") if f.is_file()]

        self.roles.append(AnsibleRole(
            name=role_name,
            path=str(role_path),
            tasks=tasks,
            handlers=handlers,
            vars=vars_dict,
            defaults=defaults,
            dependencies=dependencies,
            templates=templates,
            files=files
        ))

    def _find_inventories(self, directory: Path) -> None:
        """Find and parse Ansible inventories."""
        # Look for inventory files
        inventory_patterns = [
            "inventory",
            "inventory.yml",
            "inventory.yaml",
            "inventory.ini",
            "hosts",
            "hosts.yml",
            "hosts.yaml",
            "hosts.ini"
        ]

        for pattern in inventory_patterns:
            for inv_file in directory.rglob(pattern):
                if inv_file.is_file():
                    self._parse_inventory(inv_file)

        # Look for inventory directories
        for inv_dir in directory.rglob("inventory"):
            if inv_dir.is_dir():
                self._parse_inventory_directory(inv_dir)

    def _parse_inventory(self, file_path: Path) -> None:
        """Parse an inventory file."""
        if file_path.suffix in ('.yml', '.yaml'):
            self._parse_yaml_inventory(file_path)
        else:
            self._parse_ini_inventory(file_path)

    def _parse_yaml_inventory(self, file_path: Path) -> None:
        """Parse a YAML inventory file."""
        try:
            content = yaml.safe_load(file_path.read_text(encoding='utf-8'))
        except:
            return

        if not isinstance(content, dict):
            return

        groups = {}

        def extract_groups(data: dict, prefix: str = "") -> None:
            for key, value in data.items():
                if key in ('all', 'ungrouped'):
                    if isinstance(value, dict):
                        if 'children' in value:
                            extract_groups(value['children'], prefix)
                        if 'hosts' in value:
                            groups[key] = list(value['hosts'].keys()) if isinstance(value['hosts'], dict) else []
                elif isinstance(value, dict):
                    group_name = f"{prefix}{key}" if prefix else key
                    if 'hosts' in value:
                        groups[group_name] = list(value['hosts'].keys()) if isinstance(value['hosts'], dict) else []
                    if 'children' in value:
                        extract_groups(value['children'], f"{group_name}:")

        extract_groups(content)

        self.inventories.append(AnsibleInventory(
            name=file_path.name,
            file_path=str(file_path),
            groups=groups
        ))

    def _parse_ini_inventory(self, file_path: Path) -> None:
        """Parse an INI-style inventory file."""
        try:
            content = file_path.read_text(encoding='utf-8')
        except:
            return

        groups = defaultdict(list)
        current_group = "ungrouped"

        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith('#') or line.startswith(';'):
                continue

            if line.startswith('[') and line.endswith(']'):
                current_group = line[1:-1].split(':')[0]
            else:
                host = line.split()[0]
                groups[current_group].append(host)

        self.inventories.append(AnsibleInventory(
            name=file_path.name,
            file_path=str(file_path),
            groups=dict(groups)
        ))

    def _parse_inventory_directory(self, dir_path: Path) -> None:
        """Parse an inventory directory structure."""
        for file_path in dir_path.iterdir():
            if file_path.is_file() and not file_path.name.startswith('.'):
                self._parse_inventory(file_path)


# ============================================================================
# Documentation Generator
# ============================================================================

class DocumentationGenerator:
    """Generates Markdown documentation with Mermaid diagrams."""

    def __init__(self, analyses: List[RepositoryAnalysis]):
        self.analyses = analyses

    def generate_all(self, output_dir: Path) -> None:
        """Generate all documentation files."""
        output_dir.mkdir(parents=True, exist_ok=True)

        # Generate main index
        self._generate_index(output_dir / "README.md")

        # Generate per-repository docs
        for analysis in self.analyses:
            repo_dir = output_dir / self._sanitize_name(analysis.name)
            repo_dir.mkdir(exist_ok=True)
            self._generate_repo_doc(analysis, repo_dir)

        # Generate overview diagrams
        self._generate_overview_diagrams(output_dir / "diagrams.md")

        print(f"\nDocumentation generated in: {output_dir}")

    def _sanitize_name(self, name: str) -> str:
        """Sanitize a name for use as a filename."""
        return re.sub(r'[^\w\-]', '_', name)

    def _generate_index(self, output_path: Path) -> None:
        """Generate the main index file."""
        lines = [
            "# Infrastructure Documentation",
            "",
            "Auto-generated documentation from Terraform and Ansible repositories.",
            "",
            "## Repositories",
            ""
        ]

        for analysis in self.analyses:
            safe_name = self._sanitize_name(analysis.name)
            lines.append(f"### [{analysis.name}]({safe_name}/README.md)")
            lines.append("")

            # Summary stats
            if analysis.resources:
                lines.append(f"- **Terraform Resources:** {len(analysis.resources)}")
            if analysis.modules:
                lines.append(f"- **Terraform Modules:** {len(analysis.modules)}")
            if analysis.playbooks:
                lines.append(f"- **Ansible Playbooks:** {len(analysis.playbooks)}")
            if analysis.roles:
                lines.append(f"- **Ansible Roles:** {len(analysis.roles)}")
            lines.append("")

        # Quick navigation
        lines.extend([
            "## Quick Navigation",
            "",
            "- [Overview Diagrams](diagrams.md)",
            ""
        ])

        # Provider summary
        all_providers = set()
        for analysis in self.analyses:
            for provider in analysis.providers:
                all_providers.add(provider.name)

        if all_providers:
            lines.extend([
                "## Cloud Providers Used",
                "",
            ])
            for provider in sorted(all_providers):
                lines.append(f"- {provider}")
            lines.append("")

        output_path.write_text('\n'.join(lines))

    def _generate_repo_doc(self, analysis: RepositoryAnalysis, output_dir: Path) -> None:
        """Generate documentation for a single repository."""
        # Main README
        self._generate_repo_readme(analysis, output_dir / "README.md")

        # Terraform documentation
        if any([analysis.resources, analysis.modules, analysis.variables,
                analysis.outputs, analysis.providers, analysis.data_sources]):
            self._generate_terraform_doc(analysis, output_dir / "terraform.md")

        # Ansible documentation
        if any([analysis.playbooks, analysis.roles, analysis.inventories]):
            self._generate_ansible_doc(analysis, output_dir / "ansible.md")

        # Diagrams
        self._generate_repo_diagrams(analysis, output_dir / "diagrams.md")

    def _generate_repo_readme(self, analysis: RepositoryAnalysis, output_path: Path) -> None:
        """Generate README for a repository."""
        lines = [
            f"# {analysis.name}",
            "",
            f"**Path:** `{analysis.path}`",
            "",
            "## Overview",
            "",
        ]

        # Stats table
        lines.extend([
            "| Component | Count |",
            "|-----------|-------|",
        ])

        if analysis.resources:
            lines.append(f"| Terraform Resources | {len(analysis.resources)} |")
        if analysis.modules:
            lines.append(f"| Terraform Modules | {len(analysis.modules)} |")
        if analysis.variables:
            lines.append(f"| Terraform Variables | {len(analysis.variables)} |")
        if analysis.outputs:
            lines.append(f"| Terraform Outputs | {len(analysis.outputs)} |")
        if analysis.providers:
            lines.append(f"| Terraform Providers | {len(analysis.providers)} |")
        if analysis.playbooks:
            lines.append(f"| Ansible Playbooks | {len(analysis.playbooks)} |")
        if analysis.roles:
            lines.append(f"| Ansible Roles | {len(analysis.roles)} |")
        if analysis.inventories:
            lines.append(f"| Ansible Inventories | {len(analysis.inventories)} |")

        lines.append("")

        # Navigation
        lines.extend([
            "## Documentation",
            "",
        ])

        if any([analysis.resources, analysis.modules, analysis.variables]):
            lines.append("- [Terraform Documentation](terraform.md)")
        if any([analysis.playbooks, analysis.roles]):
            lines.append("- [Ansible Documentation](ansible.md)")
        lines.append("- [Diagrams](diagrams.md)")
        lines.append("")

        # Quick summary of resources by type
        if analysis.resources:
            lines.extend([
                "## Resource Summary",
                "",
            ])

            by_type = defaultdict(list)
            for resource in analysis.resources:
                by_type[resource.resource_type].append(resource.name)

            for resource_type in sorted(by_type.keys()):
                names = by_type[resource_type]
                lines.append(f"- **{resource_type}** ({len(names)}): {', '.join(names[:5])}")
                if len(names) > 5:
                    lines[-1] += f" ... and {len(names) - 5} more"
            lines.append("")

        output_path.write_text('\n'.join(lines))

    def _generate_terraform_doc(self, analysis: RepositoryAnalysis, output_path: Path) -> None:
        """Generate Terraform documentation."""
        lines = [
            f"# Terraform Documentation - {analysis.name}",
            "",
        ]

        # Providers
        if analysis.providers:
            lines.extend([
                "## Providers",
                "",
                "| Provider | Version | Alias |",
                "|----------|---------|-------|",
            ])
            for provider in analysis.providers:
                version = provider.version or "Not specified"
                alias = provider.alias or "-"
                lines.append(f"| {provider.name} | {version} | {alias} |")
            lines.append("")

        # Modules
        if analysis.modules:
            lines.extend([
                "## Modules",
                "",
            ])
            for module in analysis.modules:
                lines.extend([
                    f"### {module.name}",
                    "",
                    f"- **Source:** `{module.source}`",
                ])
                if module.version:
                    lines.append(f"- **Version:** {module.version}")
                lines.append(f"- **File:** `{module.file_path}`")

                if module.inputs:
                    lines.extend([
                        "",
                        "**Inputs:**",
                        ""
                    ])
                    for key, value in list(module.inputs.items())[:10]:
                        lines.append(f"- `{key}`: {value}")
                    if len(module.inputs) > 10:
                        lines.append(f"- ... and {len(module.inputs) - 10} more")
                lines.append("")

        # Resources
        if analysis.resources:
            lines.extend([
                "## Resources",
                "",
            ])

            # Group by provider
            by_provider = defaultdict(list)
            for resource in analysis.resources:
                by_provider[resource.provider].append(resource)

            for provider in sorted(by_provider.keys()):
                lines.extend([
                    f"### {provider.upper()} Resources",
                    "",
                    "| Type | Name | File |",
                    "|------|------|------|",
                ])
                for resource in by_provider[provider]:
                    rel_path = Path(resource.file_path).name
                    lines.append(f"| `{resource.resource_type}` | {resource.name} | {rel_path}:{resource.line_number} |")
                lines.append("")

        # Data Sources
        if analysis.data_sources:
            lines.extend([
                "## Data Sources",
                "",
                "| Type | Name | Provider |",
                "|------|------|----------|",
            ])
            for ds in analysis.data_sources:
                lines.append(f"| `{ds.data_type}` | {ds.name} | {ds.provider} |")
            lines.append("")

        # Variables
        if analysis.variables:
            lines.extend([
                "## Variables",
                "",
                "| Name | Type | Default | Description |",
                "|------|------|---------|-------------|",
            ])
            for var in analysis.variables:
                default = "Required" if var.default is None else f"`{var.default}`"
                if var.sensitive:
                    default = "🔒 Sensitive"
                desc = var.description[:50] + "..." if len(var.description) > 50 else var.description
                lines.append(f"| `{var.name}` | {var.var_type} | {default} | {desc} |")
            lines.append("")

        # Outputs
        if analysis.outputs:
            lines.extend([
                "## Outputs",
                "",
                "| Name | Description | Sensitive |",
                "|------|-------------|-----------|",
            ])
            for output in analysis.outputs:
                sensitive = "Yes" if output.sensitive else "No"
                desc = output.description[:50] + "..." if len(output.description) > 50 else output.description
                lines.append(f"| `{output.name}` | {desc} | {sensitive} |")
            lines.append("")

        output_path.write_text('\n'.join(lines))

    def _generate_ansible_doc(self, analysis: RepositoryAnalysis, output_path: Path) -> None:
        """Generate Ansible documentation."""
        lines = [
            f"# Ansible Documentation - {analysis.name}",
            "",
        ]

        # Playbooks
        if analysis.playbooks:
            lines.extend([
                "## Playbooks",
                "",
            ])
            for playbook in analysis.playbooks:
                lines.extend([
                    f"### {playbook.name}",
                    "",
                    f"- **Hosts:** `{playbook.hosts}`",
                    f"- **File:** `{playbook.file_path}`",
                ])

                if playbook.roles:
                    lines.append(f"- **Roles:** {', '.join(playbook.roles)}")

                if playbook.tags:
                    lines.append(f"- **Tags:** {', '.join(playbook.tags)}")

                if playbook.tasks:
                    lines.extend([
                        "",
                        f"**Tasks ({len(playbook.tasks)}):**",
                        ""
                    ])
                    for task in playbook.tasks[:10]:
                        if isinstance(task, dict):
                            task_name = task.get('name', 'Unnamed task')
                            task_module = self._get_task_module(task)
                            lines.append(f"- {task_name} (`{task_module}`)")
                    if len(playbook.tasks) > 10:
                        lines.append(f"- ... and {len(playbook.tasks) - 10} more tasks")
                lines.append("")

        # Roles
        if analysis.roles:
            lines.extend([
                "## Roles",
                "",
            ])
            for role in analysis.roles:
                lines.extend([
                    f"### {role.name}",
                    "",
                    f"- **Path:** `{role.path}`",
                ])

                if role.dependencies:
                    lines.append(f"- **Dependencies:** {', '.join(role.dependencies)}")

                if role.tasks:
                    lines.append(f"- **Tasks:** {len(role.tasks)}")

                if role.handlers:
                    lines.append(f"- **Handlers:** {len(role.handlers)}")

                if role.templates:
                    lines.append(f"- **Templates:** {', '.join(role.templates[:5])}")
                    if len(role.templates) > 5:
                        lines[-1] += f" ... and {len(role.templates) - 5} more"

                if role.defaults:
                    lines.extend([
                        "",
                        "**Default Variables:**",
                        ""
                    ])
                    for key, value in list(role.defaults.items())[:10]:
                        lines.append(f"- `{key}`: {value}")
                    if len(role.defaults) > 10:
                        lines.append(f"- ... and {len(role.defaults) - 10} more")

                lines.append("")

        # Inventories
        if analysis.inventories:
            lines.extend([
                "## Inventories",
                "",
            ])
            for inventory in analysis.inventories:
                lines.extend([
                    f"### {inventory.name}",
                    "",
                    f"- **File:** `{inventory.file_path}`",
                    "",
                ])

                if inventory.groups:
                    lines.append("**Groups:**")
                    lines.append("")
                    for group, hosts in inventory.groups.items():
                        lines.append(f"- `{group}`: {len(hosts)} hosts")
                    lines.append("")

        output_path.write_text('\n'.join(lines))

    def _get_task_module(self, task: Dict[str, Any]) -> str:
        """Get the module name from a task definition."""
        # Common module names to check
        modules = [
            'command', 'shell', 'script', 'raw', 'copy', 'file', 'template',
            'apt', 'yum', 'dnf', 'pip', 'package', 'service', 'systemd',
            'user', 'group', 'cron', 'lineinfile', 'blockinfile',
            'git', 'get_url', 'uri', 'debug', 'fail', 'assert',
            'include', 'include_tasks', 'import_tasks', 'include_role', 'import_role',
            'block', 'set_fact', 'wait_for', 'pause', 'docker_container',
            'kubernetes.core.k8s', 'amazon.aws.ec2_instance', 'community.general'
        ]

        for module in modules:
            if module in task:
                return module

        # Check for FQCN modules
        for key in task.keys():
            if '.' in key and key != 'ansible.builtin.include_tasks':
                return key

        return "unknown"

    def _generate_repo_diagrams(self, analysis: RepositoryAnalysis, output_path: Path) -> None:
        """Generate diagrams for a repository."""
        lines = [
            f"# Diagrams - {analysis.name}",
            "",
        ]

        # Resource dependency diagram
        if analysis.resources:
            lines.extend(self._generate_resource_diagram(analysis))

        # Module relationship diagram
        if analysis.modules:
            lines.extend(self._generate_module_diagram(analysis))

        # Ansible role dependencies
        if analysis.roles:
            lines.extend(self._generate_role_diagram(analysis))

        # Playbook flow
        if analysis.playbooks:
            lines.extend(self._generate_playbook_diagram(analysis))

        output_path.write_text('\n'.join(lines))

    def _generate_resource_diagram(self, analysis: RepositoryAnalysis) -> List[str]:
        """Generate resource dependency diagram."""
        lines = [
            "## Resource Dependencies",
            "",
            "```mermaid",
            "graph TD",
        ]

        # Create nodes for each resource
        node_map = {}
        for i, resource in enumerate(analysis.resources[:30]):  # Limit for readability
            node_id = f"R{i}"
            node_map[f"{resource.resource_type}.{resource.name}"] = node_id
            # Truncate long names
            label = f"{resource.resource_type}\\n{resource.name}"
            if len(label) > 40:
                label = label[:37] + "..."
            lines.append(f"    {node_id}[\"{label}\"]")

        # Create edges for dependencies
        for resource in analysis.resources[:30]:
            src_id = node_map.get(f"{resource.resource_type}.{resource.name}")
            if not src_id:
                continue

            for dep in resource.dependencies:
                dst_id = node_map.get(dep)
                if dst_id:
                    lines.append(f"    {src_id} --> {dst_id}")

        # Style by provider
        providers = set(r.provider for r in analysis.resources[:30])
        colors = ['#FF6B6B', '#4ECDC4', '#45B7D1', '#96CEB4', '#FFEAA7', '#DDA0DD']

        for i, provider in enumerate(sorted(providers)):
            color = colors[i % len(colors)]
            provider_nodes = [node_map[f"{r.resource_type}.{r.name}"]
                           for r in analysis.resources[:30]
                           if r.provider == provider and f"{r.resource_type}.{r.name}" in node_map]
            if provider_nodes:
                lines.append(f"    style {' '.join(provider_nodes)} fill:{color}")

        lines.extend([
            "```",
            "",
        ])

        return lines

    def _generate_module_diagram(self, analysis: RepositoryAnalysis) -> List[str]:
        """Generate module relationship diagram."""
        lines = [
            "## Module Structure",
            "",
            "```mermaid",
            "graph LR",
            "    Root[\"Root Module\"]",
        ]

        for i, module in enumerate(analysis.modules):
            node_id = f"M{i}"
            source_short = module.source.split('/')[-1] if '/' in module.source else module.source
            if len(source_short) > 25:
                source_short = source_short[:22] + "..."

            lines.append(f"    {node_id}[\"{module.name}\\n{source_short}\"]")
            lines.append(f"    Root --> {node_id}")

        lines.extend([
            "```",
            "",
        ])

        return lines

    def _generate_role_diagram(self, analysis: RepositoryAnalysis) -> List[str]:
        """Generate role dependency diagram."""
        lines = [
            "## Ansible Role Dependencies",
            "",
            "```mermaid",
            "graph TD",
        ]

        node_map = {}
        for i, role in enumerate(analysis.roles):
            node_id = f"Role{i}"
            node_map[role.name] = node_id
            lines.append(f"    {node_id}[\"{role.name}\"]")

        for role in analysis.roles:
            src_id = node_map.get(role.name)
            for dep in role.dependencies:
                dst_id = node_map.get(dep)
                if dst_id:
                    lines.append(f"    {src_id} --> {dst_id}")

        lines.extend([
            "```",
            "",
        ])

        return lines

    def _generate_playbook_diagram(self, analysis: RepositoryAnalysis) -> List[str]:
        """Generate playbook flow diagram."""
        lines = [
            "## Playbook Execution Flow",
            "",
            "```mermaid",
            "graph TD",
        ]

        for i, playbook in enumerate(analysis.playbooks):
            pb_id = f"PB{i}"
            pb_name = playbook.name[:30] + "..." if len(playbook.name) > 30 else playbook.name
            lines.append(f"    {pb_id}{{{\"{pb_name}\"}}}")

            # Add hosts
            host_id = f"H{i}"
            lines.append(f"    {host_id}[(\"{playbook.hosts}\")]")
            lines.append(f"    {pb_id} --> {host_id}")

            # Add roles
            for j, role in enumerate(playbook.roles[:5]):
                role_id = f"R{i}_{j}"
                lines.append(f"    {role_id}[\"{role}\"]")
                lines.append(f"    {host_id} --> {role_id}")

        lines.extend([
            "```",
            "",
        ])

        return lines

    def _generate_overview_diagrams(self, output_path: Path) -> None:
        """Generate overview diagrams across all repositories."""
        lines = [
            "# Infrastructure Overview Diagrams",
            "",
            "## Repository Overview",
            "",
            "```mermaid",
            "graph TB",
            "    subgraph Infrastructure",
        ]

        for i, analysis in enumerate(self.analyses):
            repo_id = f"Repo{i}"
            lines.append(f"        {repo_id}[\"{analysis.name}\"]")

        lines.append("    end")

        # Add provider breakdown
        lines.append("    subgraph Providers")
        all_providers = set()
        for analysis in self.analyses:
            for provider in analysis.providers:
                all_providers.add(provider.name)

        for i, provider in enumerate(sorted(all_providers)):
            lines.append(f"        P{i}((\"{provider}\"))")

        lines.append("    end")

        # Connect repos to providers
        for i, analysis in enumerate(self.analyses):
            repo_providers = set(p.name for p in analysis.providers)
            for j, provider in enumerate(sorted(all_providers)):
                if provider in repo_providers:
                    lines.append(f"    Repo{i} --> P{j}")

        lines.extend([
            "```",
            "",
        ])

        # Resource type distribution
        lines.extend([
            "## Resource Distribution by Type",
            "",
            "```mermaid",
            "pie title Resource Types Across All Repositories",
        ])

        type_counts = defaultdict(int)
        for analysis in self.analyses:
            for resource in analysis.resources:
                type_counts[resource.provider] += 1

        for provider, count in sorted(type_counts.items(), key=lambda x: -x[1])[:10]:
            lines.append(f"    \"{provider}\" : {count}")

        lines.extend([
            "```",
            "",
        ])

        # Ansible overview
        total_playbooks = sum(len(a.playbooks) for a in self.analyses)
        total_roles = sum(len(a.roles) for a in self.analyses)

        if total_playbooks or total_roles:
            lines.extend([
                "## Ansible Overview",
                "",
                "```mermaid",
                "graph LR",
                "    subgraph Playbooks",
            ])

            pb_count = 0
            for analysis in self.analyses:
                for playbook in analysis.playbooks[:5]:
                    lines.append(f"        PB{pb_count}[\"{playbook.name[:20]}\"]")
                    pb_count += 1

            lines.append("    end")
            lines.append("    subgraph Roles")

            role_count = 0
            for analysis in self.analyses:
                for role in analysis.roles[:10]:
                    lines.append(f"        Role{role_count}[\"{role.name}\"]")
                    role_count += 1

            lines.append("    end")
            lines.extend([
                "```",
                "",
            ])

        output_path.write_text('\n'.join(lines))


# ============================================================================
# Main Application
# ============================================================================

def analyze_repository(repo_path: Path) -> RepositoryAnalysis:
    """Analyze a single repository."""
    print(f"\nAnalyzing: {repo_path}")

    analysis = RepositoryAnalysis(
        name=repo_path.name,
        path=str(repo_path)
    )

    # Parse Terraform
    tf_parser = TerraformParser()
    tf_parser.parse_directory(repo_path)

    analysis.resources = tf_parser.resources
    analysis.modules = tf_parser.modules
    analysis.variables = tf_parser.variables
    analysis.outputs = tf_parser.outputs
    analysis.providers = tf_parser.providers
    analysis.data_sources = tf_parser.data_sources

    print(f"  Found {len(analysis.resources)} Terraform resources")
    print(f"  Found {len(analysis.modules)} Terraform modules")

    # Parse Ansible
    ansible_parser = AnsibleParser()
    ansible_parser.parse_directory(repo_path)

    analysis.playbooks = ansible_parser.playbooks
    analysis.roles = ansible_parser.roles
    analysis.inventories = ansible_parser.inventories

    print(f"  Found {len(analysis.playbooks)} Ansible playbooks")
    print(f"  Found {len(analysis.roles)} Ansible roles")

    return analysis


def load_config(config_path: Path) -> List[Path]:
    """Load repository paths from a config file."""
    try:
        content = yaml.safe_load(config_path.read_text())
        if isinstance(content, dict) and 'repositories' in content:
            return [Path(p).expanduser().resolve() for p in content['repositories']]
        elif isinstance(content, list):
            return [Path(p).expanduser().resolve() for p in content]
    except Exception as e:
        print(f"Error loading config: {e}", file=sys.stderr)
        sys.exit(1)

    return []


def main():
    parser = argparse.ArgumentParser(
        description="Generate infrastructure documentation from Terraform and Ansible repositories",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s /path/to/repo1 /path/to/repo2 --output docs/
  %(prog)s --config repos.yaml --output docs/
  %(prog)s . --output ./infrastructure-docs

Config file format (repos.yaml):
  repositories:
    - /path/to/repo1
    - /path/to/repo2
    - ~/projects/infrastructure
        """
    )

    parser.add_argument(
        'repositories',
        nargs='*',
        help='Paths to repositories to analyze'
    )

    parser.add_argument(
        '-c', '--config',
        type=Path,
        help='Path to YAML config file with repository list'
    )

    parser.add_argument(
        '-o', '--output',
        type=Path,
        default=Path('infrastructure-docs'),
        help='Output directory for documentation (default: infrastructure-docs)'
    )

    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose output'
    )

    args = parser.parse_args()

    # Gather repository paths
    repo_paths: List[Path] = []

    if args.config:
        repo_paths.extend(load_config(args.config))

    for repo in args.repositories:
        repo_paths.append(Path(repo).expanduser().resolve())

    if not repo_paths:
        print("Error: No repositories specified.", file=sys.stderr)
        print("Use: python infra_doc.py /path/to/repo or --config repos.yaml", file=sys.stderr)
        sys.exit(1)

    # Validate paths
    valid_paths = []
    for path in repo_paths:
        if path.exists() and path.is_dir():
            valid_paths.append(path)
        else:
            print(f"Warning: Skipping invalid path: {path}", file=sys.stderr)

    if not valid_paths:
        print("Error: No valid repository paths found.", file=sys.stderr)
        sys.exit(1)

    print(f"Infrastructure Documentation Generator")
    print(f"=" * 40)
    print(f"Analyzing {len(valid_paths)} repositories...")

    # Analyze repositories
    analyses = []
    for repo_path in valid_paths:
        analysis = analyze_repository(repo_path)
        analyses.append(analysis)

    # Generate documentation
    print(f"\nGenerating documentation...")
    generator = DocumentationGenerator(analyses)
    generator.generate_all(args.output.resolve())

    # Print summary
    print(f"\n{'=' * 40}")
    print("Summary:")
    print(f"  Repositories analyzed: {len(analyses)}")
    print(f"  Total Terraform resources: {sum(len(a.resources) for a in analyses)}")
    print(f"  Total Terraform modules: {sum(len(a.modules) for a in analyses)}")
    print(f"  Total Ansible playbooks: {sum(len(a.playbooks) for a in analyses)}")
    print(f"  Total Ansible roles: {sum(len(a.roles) for a in analyses)}")
    print(f"\nDocumentation written to: {args.output.resolve()}")


if __name__ == "__main__":
    main()
