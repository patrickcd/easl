# EASL Power Platform Architecture Overhaul & ALM Implementation
**Document Version:** 1.0.0  
**Author:** Senior Systems Architect & Lead Engineer  
**Target Platform:** Dataverse / Power Platform CLI / Python 3.11+ / Linux Terminal Workstation  
**Deployment Target:** EASL Microsoft 365 / Dataverse Tenant  

---

## Executive Summary & Architecture Goals

EASL (a homeless outreach charity) currently relies on a fragmented, brittle Dataverse environment. Custom logic is hidden behind unmanaged, undocumented JavaScript form extensions, and configuration changes are executed directly via the browser UI. This creates a "black box" system that cannot be cleanly exported, version-controlled, or audited, leaving EASL vulnerable to contractor churn and technical debt.

This project overhauls the EASL platform architecture by establishing a **code-first, terminal-native Application Lifecycle Management (ALM) pipeline**.

### Core Technical Principles
1. **Source Code as the Single Source of Truth:** System schemas (entities, fields, relationships) are declared in type-safe Python structs using `msgspec` and committed to Git.
2. **Deterministic Identity:** Every database entity, field, and relationship uses deterministic GUIDs (`uuid.uuid5`) to prevent identity drift across environments.
3. **Bandwidth-Optimized Build Loop:** Designed for low-latency terminal execution on Linux. Local generation and compilation (`pac solution pack`) eliminate web portal overhead on poor connections, reducing network traffic to a single compressed upload.
4. **Phased UI Rollout:** 
   - **Phase 1:** Deliver a clean, stable Model-Driven App and standard forms built natively via the code pipeline to restore core operations instantly.
   - **Phase 2:** Replace Model-Driven forms with a bespoke, mobile-optimized Vue 3 + Element Plus Single Page Application (SPA) Web Resource, preparing an abstraction layer for potential future migration off Dataverse.
5. **Reverse Reconciliation:** A documented workflow allows necessary emergency UI tweaks in Dev to be extracted (`pac solution unpack`), diffed, and reconciled back into the Python source code.

---

## Phase 1 Architecture & Build Pipeline

In Phase 1, we eliminate the legacy JavaScript customizations and rebuild the Dataverse backend using Python-driven XML generation compiled into standard Dataverse unmanaged solution packages.

### System Topology Diagram

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                       LOCAL LINUX WORKSTATION (DEV)                         │
│                                                                             │
│  ┌───────────────────────┐         ┌─────────────────────────────────────┐  │
│  │  schema.py            │         │  generate_schema.py                 │  │
│  │  (msgspec.Struct)     ├────────►│  (In-Memory Validation & Jinja2)    │  │
│  └───────────────────────┘         └──────────────────┬──────────────────┘  │
│                                                       │                     │
│                                                       ▼                     │
│  ┌───────────────────────┐         ┌─────────────────────────────────────┐  │
│  │  lxml Validation      │◄────────┤  src/Entities/<entity>/             │  │
│  │  (Customizations.xsd) │         │  (Entity.xml, Fields/*.xml)         │  │
│  └───────────────────────┘         └──────────────────┬──────────────────┘  │
│                                                       │                     │
│                                                       ▼                     │
│                                    ┌─────────────────────────────────────┐  │
│                                    │  pac solution pack                  │  │
│                                    │  (Outputs bin/EaslCore.zip)         │  │
│                                    └──────────────────┬──────────────────┘  │
└───────────────────────────────────────────────────────┼─────────────────────┘
                                                        │
                                                        │ (Single HTTP POST over 4G)
                                                        ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            DATAVERSE TENANT                                 │
│                                                                             │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  Development Environment (Import Unmanaged Solution ZIP)              │  │
│  └───────────────────────────────────┬───────────────────────────────────┘  │
│                                      │                                      │
│                                      ▼                                      │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  GitHub Actions CI/CD Pipeline ──► Staging & Live (Managed Solutions) │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Python Schema Definition Engine (`msgspec`)

The schema engine relies on `msgspec.Struct` to provide compile-time type validation, speed, and deterministic identity generation.

### 1. `schema_types.py`

```python
import uuid
import msgspec
from typing import Literal, List, Optional

# Namespace DNS UUID for deterministic GUID generation across all EASL builds
EASL_NAMESPACE = uuid.UUID("a3b8c9d0-1e2f-4a5b-8c7d-9e0f1a2b3c4d")

FieldType = Literal["string", "money", "datetime", "integer", "boolean", "lookup", "choice"]

class Field(msgspec.Struct, kw_only=True):
    name: str  # e.g., "easl_vulnerabilityscore"
    display_name: str
    type: FieldType
    max_length: Optional[int] = 100
    required: bool = False
    description: Optional[str] = None
    target_entity: Optional[str] = None  # Required if type == "lookup"

    @property
    def guid(self) -> str:
        """Generates a deterministic, immutable GUID based on field logical name."""
        return str(uuid.uuid5(EASL_NAMESPACE, f"field.{self.name}"))

class Entity(msgspec.Struct, kw_only=True):
    name: str  # e.g., "easl_client"
    display_name: str
    plural_name: str
    fields: List[Field]

    @property
    def guid(self) -> str:
        """Generates a deterministic GUID for the table definition."""
        return str(uuid.uuid5(EASL_NAMESPACE, f"entity.{self.name}"))
```

### 2. `schema_definition.py`

```python
from schema_types import Entity, Field

CLIENT_ENTITY = Entity(
    name="easl_client",
    display_name="Outreach Client",
    plural_name="Outreach Clients",
    fields=[
        Field(
            name="easl_clientid",
            display_name="Client Code",
            type="string",
            max_length=50,
            required=True,
            description="GDPR-compliant primary key."
        ),
        Field(
            name="easl_firstinitial",
            display_name="First Initial",
            type="string",
            max_length=10
        ),
        Field(
            name="easl_vulnerabilityscore",
            display_name="Vulnerability Score",
            type="integer",
            required=True
        ),
        Field(
            name="easl_lastseen",
            display_name="Last Seen Date",
            type="datetime"
        )
    ]
)

ALL_ENTITIES = [CLIENT_ENTITY]
```

---

## Dataverse XML Generation & Verification

The generator parses `ALL_ENTITIES` and emits XML structures directly into the solution folder `src/Entities/`.

### 1. Jinja2 Field XML Template (`string_field.xml.j2`)

```xml
<attribute PhysicalName="{{ field.name }}">
  <Type>nvarchar</Type>
  <Name>{{ field.name }}</Name>
  <LogicalName>{{ field.name }}</LogicalName>
  <RequiredLevel>{{ "required" if field.required else "none" }}</RequiredLevel>
  <DisplayNames>
    <DisplayName description="{{ field.display_name }}" languagecode="1033" />
  </DisplayNames>
  <MaxLength>{{ field.max_length }}</MaxLength>
  <OptionSetName></OptionSetName>
  <IsLogical>0</IsLogical>
  <MetadataId>{{ field.guid }}</MetadataId>
</attribute>
```

### 2. Local Validation Script (`validate_xml.py`)

Local validation uses `lxml` to verify the generated XML against Microsoft's official `Customizations.xsd` schema prior to packaging.

```python
import sys
from lxml import etree

def validate_customizations(xml_path: str, xsd_path: str = "schemas/Customizations.xsd") -> bool:
    try:
        with open(xsd_path, 'rb') as f_xsd:
            schema_doc = etree.parse(f_xsd)
            schema = etree.XMLSchema(schema_doc)

        with open(xml_path, 'rb') as f_xml:
            xml_doc = etree.parse(f_xml)

        if not schema.validate(xml_doc):
            print(f"[ERROR] Validation failed for {xml_path}:")
            for error in schema.error_log:
                print(f"  Line {error.line}: {error.message}")
            return False
        
        print(f"[OK] {xml_path} passed XSD validation.")
        return True
    except Exception as e:
        print(f"[CRITICAL] Validation execution failed: {e}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python validate_xml.py <path_to_xml>")
        sys.exit(1)
    success = validate_customizations(sys.argv[1])
    sys.exit(0 if success else 1)
```

---

## Terminal-Native Build Chain & Makefile

A lightweight Makefile orchestrates code generation, validation, packaging, and Dataverse deployment.

```makefile
# EASL Power Platform Terminal Pipeline
.PHONY: all generate validate pack import clean

SOLUTION_NAME = EaslCoreSolution
ZIP_PATH = bin/$(SOLUTION_NAME)_unmanaged.zip
SRC_DIR = src

all: generate validate pack import

generate:
	@echo "==> Generating XML schema from msgspec structs..."
	python3 generate_schema.py

validate:
	@echo "==> Validating generated XML against Dataverse XSD schemas..."
	python3 validate_xml.py $(SRC_DIR)/Other/Customizations.xml

pack:
	@echo "==> Packing Solution files into ZIP..."
	@mkdir -p bin
	pac solution pack --zipfile $(ZIP_PATH) --folder $(SRC_DIR) --packagetype Unmanaged

import:
	@echo "==> Deploying Unmanaged Solution to Development Environment over 4G..."
	pac solution import --path $(ZIP_PATH) --activate-plugins

clean:
	@echo "==> Cleaning build artifacts..."
	rm -rf bin/
	rm -rf $(SRC_DIR)/Entities/*
```

---

## Phase 2 Roadmap: Vue 3 Custom UI Web Resource

Phase 2 abstracts the user interface into a Vue 3 Single Page Application (SPA) embedded as a full-page Web Resource within Dataverse. 
This removes Microsoft UI complexities, improves mobile usability for outreach workers, 
and provides an off-ramp architecture for alternative backends (e.g., Supabase) if licensing costs demand it.

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                        PHASE 2 VUE 3 ARCHITECTURE                           │
│                                                                             │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │ Vue 3 + Element Plus + Pinia Colada Mobile SPA                        │  │
│  └───────────────────────────────────┬───────────────────────────────────┘  │
│                                      │                                      │
│                                      ▼                                      │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │ OData v4 REST API Layer (fetch / Axios)                               │  │
│  └───────────────────────────────────┬───────────────────────────────────┘  │
│                                      │                                      │
│                       ┌──────────────┴──────────────┐                       │
│                       │                             │                       │
│                       ▼                             ▼                       │
│  ┌─────────────────────────┐             ┌──────────────────────────────┐   │
│  │ CURRENT BACKEND         │             │ FUTURE MIGRATION OPTION      │   │
│  │ Dataverse Web API       │             │ Supabase / PostgreSQL        │   │
│  │ (Entra ID Auth Implicit)│             │ (Entra ID SSO via MSAL.js)   │   │
│  └─────────────────────────┘             └──────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1. Vite Configuration (`vue_app/vite.config.ts`)
Configured to bundle assets cleanly into predictable directory locations compatible with `pac solution pack`.

```typescript
import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
import path from 'path';

export default defineConfig({
  plugins: [vue()],
  base: './', // Ensures relative path resolution within Dataverse Web Resource iframe
  build: {
    outDir: path.resolve(__dirname, '../src/WebResources/easl_/app'),
    emptyOutDir: true,
    rollupOptions: {
      output: {
        entryFileNames: 'js/[name].js',
        chunkFileNames: 'js/[name].js',
        assetFileNames: 'css/[name].[ext]'
      }
    }
  }
});
```

### 2. Pinia Colada DataStore Example (`vue_app/src/stores/clientStore.ts`)

```typescript
import { defineStore } from 'pinia';
import { ref } from 'vue';

export interface ClientRecord {
  easl_clientid: string;
  easl_firstinitial: string;
  easl_vulnerabilityscore: number;
  easl_lastseen?: string;
}

export const useClientStore = defineStore('clientStore', () => {
  const clients = ref<ClientRecord[]>([]);
  const loading = ref(false);

  async function fetchClients() {
    loading.value = true;
    try {
      const response = await fetch(
        '/api/data/v9.2/easl_clients?$select=easl_clientid,easl_firstinitial,easl_vulnerabilityscore,easl_lastseen&$top=100',
        {
          headers: {
            'OData-MaxVersion': '4.0',
            'OData-Version': '4.0',
            'Accept': 'application/json',
            'Content-Type': 'application/json; charset=utf-8'
          }
        }
      );
      if (!response.ok) throw new Error(`OData query failed: ${response.statusText}`);
      const data = await response.json();
      clients.value = data.value;
    } finally {
      loading.value = false;
    }
  }

  return { clients, loading, fetchClients };
});
```

---

## Reverse Reconciliation Workflow

When an emergency or visual modification is made via the Power Apps Dev Portal UI, the following reconciliation process must be executed to incorporate changes back into source code, preventing configuration drift.

### Step-by-Step Execution Protocol

```bash
# 1. Create a dedicated reconciliation branch in Git
git checkout -b sync/ui-reconciliation

# 2. Export the unmanaged solution from the Dev Dataverse environment
pac solution export --name EaslCoreSolution --path bin/EaslCore_dev.zip --managed false

# 3. Unpack the ZIP package into a temporary directory
pac solution unpack --zipfile bin/EaslCore_dev.zip --folder src_temp --packagetype Unmanaged

# 4. Perform a recursive diff to inspect portal modifications
diff -r -u src/Entities/ src_temp/Entities/

# 5. Manual Reconciliation Tasks:
#    a. Copy verified XML additions from src_temp/ to src/
#    b. Update schema_definition.py with corresponding msgspec.Struct definitions
#    c. Verify deterministic GUID alignments

# 6. Clean up temporary extraction directories
rm -rf bin/EaslCore_dev.zip src_temp/

# 7. Execute round-trip validation build to confirm integrity
make clean && make

# 8. Commit changes and push branch for Pull Request review
git add .
git commit -m "feat(reconciliation): sync UI schema additions from Dev portal"
git push origin sync/ui-reconciliation
```

---

## Documentation & Handover Standard (`README.md`)

The following documentation block must be placed in the repository root to ensure future maintainers or AI agents can extend the system without creating technical debt.

```markdown
# EASL Power Platform Core System

This repository contains the official, version-controlled architecture for EASL's Dataverse solution.

## How to Extend or Maintain This System

### Adding or Modifying a Database Field
1. Open `schema_definition.py`.
2. Locate the relevant `Entity` struct and add a new `Field` definition.
3. Run `make generate` to output the updated Dataverse XML files.
4. Run `make validate` to verify the generated files against Microsoft XSD schemas.
5. Run `make pack` and `make import` to push changes to the Development environment.

### Modifying the Phase 2 Vue 3 UI
1. Navigate to the `vue_app/` directory.
2. Run `npm run dev` to launch the local Vite development server with mock API handlers.
3. Make required UI adjustments inside `src/components/`.
4. Run `npm run build` to compile static assets directly into `src/WebResources/`.
5. Run `make pack` and `make import` to deploy the updated Web Resource.

### Automated CI/CD Deployments
Committed changes merged into the `main` branch trigger a GitHub Actions pipeline that packages the solution as **Managed** and deploys it automatically to Staging and Production. Manual browser edits in Production are strictly prohibited.
```
