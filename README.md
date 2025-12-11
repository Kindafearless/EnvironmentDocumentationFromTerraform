# Infrastructure Documentation Generator

Automatically analyze and document infrastructure-as-code from multiple Terraform and Ansible repositories. Generates comprehensive Markdown documentation with Mermaid diagrams.

## Features

- **Multi-Repository Support**: Analyze multiple repositories in a single run
- **Terraform Analysis**:
  - Resources and their dependencies
  - Modules and their sources/versions
  - Variables and outputs
  - Provider configurations
  - Data sources
- **Ansible Analysis**:
  - Playbooks with tasks and roles
  - Role definitions with dependencies
  - Inventory files (YAML and INI formats)
- **Rich Documentation Output**:
  - Markdown files with tables and structured content
  - Mermaid diagrams for visualization
  - Cross-repository overview
- **Flexible Configuration**:
  - Command-line repository paths
  - YAML configuration file support

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd EnvironmentDocumentationFromTerraform

# Install dependencies
pip install -r requirements.txt
```

## Usage

### Basic Usage

Analyze a single repository:

```bash
python infra_doc.py /path/to/your/repo --output docs/
```

Analyze multiple repositories:

```bash
python infra_doc.py /path/to/repo1 /path/to/repo2 /path/to/repo3 --output docs/
```

### Using a Configuration File

Create a `repos.yaml` file:

```yaml
repositories:
  - /path/to/terraform-aws-infrastructure
  - /path/to/ansible-configuration
  - ~/projects/kubernetes-deployment
```

Run with the config:

```bash
python infra_doc.py --config repos.yaml --output docs/
```

### Command Line Options

```
usage: infra_doc.py [-h] [-c CONFIG] [-o OUTPUT] [-v] [repositories ...]

Generate infrastructure documentation from Terraform and Ansible repositories

positional arguments:
  repositories          Paths to repositories to analyze

options:
  -h, --help            show this help message and exit
  -c, --config CONFIG   Path to YAML config file with repository list
  -o, --output OUTPUT   Output directory for documentation (default: infrastructure-docs)
  -v, --verbose         Enable verbose output
```

## Output Structure

The generator creates the following documentation structure:

```
infrastructure-docs/
├── README.md              # Main index with overview
├── diagrams.md            # Cross-repository diagrams
├── repo-name-1/
│   ├── README.md          # Repository overview
│   ├── terraform.md       # Terraform components
│   ├── ansible.md         # Ansible components
│   └── diagrams.md        # Repository-specific diagrams
├── repo-name-2/
│   └── ...
```

## Generated Diagrams

### Resource Dependencies
Shows Terraform resource relationships and dependencies:

```mermaid
graph TD
    R0["aws_vpc\nmain"] --> R1["aws_subnet\npublic"]
    R1 --> R2["aws_instance\nweb"]
```

### Module Structure
Visualizes Terraform module hierarchy:

```mermaid
graph LR
    Root["Root Module"] --> M0["networking\nterraform-aws-modules/vpc"]
    Root --> M1["compute\nterraform-aws-modules/ec2"]
```

### Ansible Role Dependencies
Maps Ansible role relationships:

```mermaid
graph TD
    Role0["webserver"] --> Role1["common"]
    Role2["database"] --> Role1
```

### Playbook Flow
Shows playbook execution structure:

```mermaid
graph TD
    PB0{{"Deploy Application"}} --> H0[("webservers")]
    H0 --> R0_0["nginx"]
    H0 --> R0_1["app"]
```

## Supported File Formats

### Terraform
- `.tf` files (HCL format)
- Extracts: resources, modules, variables, outputs, providers, data sources

### Ansible
- Playbooks: `.yml`, `.yaml` files with `hosts` key
- Roles: Standard role directory structure
- Inventories: YAML and INI formats

## Example Output

### Terraform Resources Table

| Type | Name | File |
|------|------|------|
| `aws_vpc` | main | main.tf:15 |
| `aws_subnet` | public | network.tf:8 |
| `aws_instance` | web | compute.tf:22 |

### Ansible Playbooks

#### Deploy Application
- **Hosts:** `webservers`
- **Roles:** nginx, app, monitoring
- **Tags:** deploy, config

## Requirements

- Python 3.7+
- PyYAML

## Limitations

- Terraform parsing uses regex patterns (not a full HCL parser)
- Complex nested structures may not be fully captured
- Very large repositories may take time to process

## Contributing

Contributions are welcome! Please feel free to submit pull requests.

## License

MIT License
