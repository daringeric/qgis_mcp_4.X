# QGISMCP - QGIS Model Context Protocol Integration

QGISMCP connects [QGIS](https://qgis.org/) to [Claude AI](https://claude.ai/chat) through the [Model Context Protocol (MCP)](https://modelcontextprotocol.io/docs/getting-started/intro), allowing Claude to directly interact with and control QGIS. This integration enables prompt assisted project creation, layer loading, code execution and more.

This project is strongly based on the [BlenderMCP](https://github.com/ahujasid/blender-mcp/tree/main) project by [Siddharth Ahuja](https://x.com/sidahuj)

> **This fork** ([daringeric/qgis_mcp_4.X](https://github.com/daringeric/qgis_mcp_4.X)) adds **QGIS 4.x / Qt6 compatibility** on top of the [upstream project](https://github.com/jjsantos01/qgis_mcp) by [jjsantos01](https://github.com/jjsantos01). The plugin now runs on both **QGIS 3.40 LTR (Qt5)** and **QGIS 4.x (Qt6)** from a single codebase (verified on QGIS 4.2.0).

## Features

- **Two-way communication**: Connect Claude AI to QGIS through a socket-based server.
- **Project manipulation**: Create, load and save projects in QGIS.
- **Layer manipulation**: Add and remove vector or raster layers to a project.
- **Execute processing**: Execute processing algorithms ([Processing Toolbox](https://docs.qgis.org/3.40/en/docs/user_manual/processing/toolbox.html)).
- **Code execution**: Run arbitrary Python code in QGIS from Claude. Very powerful, but also be very cautious using this tool.

## Components

The system consists of two main components:

1. **[QGIS plugin](/qgis_mcp_plugin/)**: A QGIS plugin that creates a socket server within QGIS to receive and execute commands.
2. **[MCP Server](/src/qgis_mcp/qgis_mcp_server.py)**: A Python server that implements the Model Context Protocol and connects to the QGIS plugin.

## Installation

### Prerequisites

- QGIS 3.40 LTR or QGIS 4.x (verified on 4.2.0)
- Claude desktop
- Python 3.12 or newer (required by the MCP server; QGIS 4.x ships its own Python 3.12)
- uv package manager:

If you're on Mac, please install uv as

```bash
brew install uv
```

On Windows Powershell

```bash
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Otherwise installation instructions are on their website: [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

**⚠️ Do not proceed before installing UV**

### 1. Get the code

Clone this fork and enter the folder:

```bash
git clone git@github.com:daringeric/qgis_mcp_4.X.git
cd qgis_mcp_4.X
```

### 2. Install the QGIS plugin

The plugin lives in the [`qgis_mcp_plugin`](/qgis_mcp_plugin/) folder. It has to end up inside your QGIS profile's `python/plugins` directory.

The easiest way to find that directory is from QGIS itself: `Settings` -> `User Profiles` -> `Open Active Profile Folder`, then open `python/plugins`. For the default profile it is usually:

| OS | QGIS 4.x | QGIS 3.x |
|----|----------|----------|
| macOS | `~/Library/Application Support/QGIS/QGIS4/profiles/default/python/plugins` | same, with `QGIS3` |
| Windows | `%APPDATA%\QGIS\QGIS4\profiles\default\python\plugins` | same, with `QGIS3` |
| Linux | `~/.local/share/QGIS/QGIS4/profiles/default/python/plugins` | same, with `QGIS3` |

**Option A — copy** (simplest): copy the whole `qgis_mcp_plugin` folder into that `plugins` directory.

**Option B — symlink** (recommended if you're working on the fork, so `git pull` updates the installed plugin in place). From the repo root:

```bash
# macOS / Linux — change QGIS4 to QGIS3 if you're on QGIS 3.x, and the base path per the table above
ln -s "$(pwd)/qgis_mcp_plugin" "$HOME/Library/Application Support/QGIS/QGIS4/profiles/default/python/plugins/qgis_mcp_plugin"
```

Then **restart QGIS** and enable the plugin: `Plugins` -> `Manage and Install Plugins…` -> `Installed` tab -> search for "QGIS MCP" -> tick its checkbox.

> **QGIS 4.x note:** the plugin only appears because its `metadata.txt` declares `supportsQt6=True` and `qgisMaximumVersion=4.99`. If it shows as incompatible, make sure you installed the whole `qgis_mcp_plugin` folder (with `metadata.txt`) and fully restarted QGIS.

### 3. Configure Claude for Desktop

Go to `Claude` > `Settings` > `Developer` > `Edit Config` > `claude_desktop_config.json` to include the following:

> If you can't find the "Developers tab" or the `claude_desktop_config.json` look at this [documentation](https://modelcontextprotocol.io/quickstart/user#2-add-the-filesystem-mcp-server).

```json
{
    "mcpServers": {
        "qgis": {
            "command": "uv",
            "args": [
                "--directory",
                "/ABSOLUTE/PATH/TO/qgis_mcp_4.X/src/qgis_mcp",
                "run",
                "qgis_mcp_server.py"
            ]
        }

    }
}
```

Replace `/ABSOLUTE/PATH/TO/qgis_mcp_4.X` with the real path where you cloned the repo, then **fully quit and reopen Claude Desktop** so it picks up the new server.

## Usage

### Starting the Connection

1. In QGIS, go to `plugins` > `QGIS MCP` > `QGIS MCP`
    ![plugins menu](/assets/imgs/qgis-plugins-menu.png)
2. Click "Start Server"
    ![start server](/assets/imgs/qgis-mcp-start-server.png)

### Using with Claude

Once the config file has been set on Claude, and the server is running on QGIS, you will see a hammer icon with tools for the QGIS MCP.

![Claude tools](assets/imgs/claude-available-tools.png)

#### Tools

- `ping` - Simple ping command to check server connectivity
- `get_qgis_info` - Get QGIS information about the current installation
- `load_project` - Load a QGIS project from the specified path
- `create_new_project` - Create a new project and save it
- `get_project_info` - Get current project information
- `add_vector_layer` - Add a vector layer to the project
- `add_raster_layer` - Add a raster layer to the project
- `get_layers` - Retrieve all layers in the current project
- `remove_layer` - Remove a layer from the project by its ID
- `zoom_to_layer` - Zoom to the extent of a specified layer
- `get_layer_features` - Retrieve features from a vector layer with an optional limit
- `execute_processing` - Execute a processing algorithm with the given parameters
- `save_project` - Save the current project to the given path
- `render_map` - Render the current map view to an image file
- `execute_code` - Execute arbitrary PyQGIS code provided as a string

### Example Commands

This is the example I used for the [demo](https://x.com/jjsantoso/status/1900293848271667395):

```plain
You have access to the tools to work with QGIS. You will do the following:
	1. Ping to check the connection. If it works, continue with the following steps.
	2. Create a new project and save it at: "C:/Users/USER/GitHub/qgis_mcp/data/cdmx.qgz"
	3. Load the vector layer: ""C:/Users/USER/GitHub/qgis_mcp/data/cdmx/mgpc_2019.shp" and name it "Colonias".
	4. Load the raster layer: "C:/Users/USER/GitHub/qgis_mcp/data/09014.tif" and name it "BJ"
	5. Zoom to the "BJ" layer.
	6. Execute the centroid algorithm on the "Colonias" layer. Skip the geometry check. Save the output to "colonias_centroids.geojson".
	7. Execute code to create a choropleth map using the "POB2010" field in the "Colonias" layer. Use the quantile classification method with 5 classes and the Spectral color ramp.
	8. Render the map to "C:/Users/USER/GitHub/qgis_mcp/data/cdmx.png"
	9. Save the project.
```
