#!/usr/bin/env python3
"""
QGIS MCP Client - Simple client to connect to the QGIS MCP server
"""

import logging
import threading
from contextlib import asynccontextmanager
import socket
import json
from typing import AsyncIterator, Dict, Any
from mcp.server.fastmcp import FastMCP, Context

logging.basicConfig(level=logging.INFO, 
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("QgisMCPServer")

# Commands with no side effects on the QGIS project. These are safe to replay
# on a fresh socket even if a previous attempt may have already run, so they can
# be retried after any failure. Mutating commands are only retried when we know
# they never reached QGIS (the send itself failed), to avoid duplicating a
# non-idempotent operation such as create_new_project or execute_code.
_IDEMPOTENT_COMMANDS = {
    "ping",
    "get_qgis_info",
    "get_project_info",
    "get_layers",
    "get_layer_features",
    "zoom_to_layer",
    "render_map",
}


class QgisMCPServer:
    def __init__(self, host='localhost', port=9876):
        self.host = host
        self.port = port
        self.socket = None
        # FastMCP dispatches sync tool calls on a thread pool, so several
        # commands can hit this shared connection at once. Serialize each
        # send/receive round-trip so requests and replies never interleave.
        self._lock = threading.Lock()

    def connect(self):
        """Connect to the QGIS MCP server"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((self.host, self.port))
            return True
        except Exception as e:
            print(f"Error connecting to server: {str(e)}")
            return False
    
    def disconnect(self):
        """Disconnect from the server"""
        if self.socket:
            self.socket.close()
            self.socket = None

    def _peer_has_closed(self):
        """Best-effort check for a peer that has already closed the socket.

        Peeks a single byte without consuming it. A readable socket that
        yields zero bytes has received the peer's FIN (the connection is
        dead); ``BlockingIOError`` means nothing is pending and the socket is
        still usable. Any other error is treated as dead. Detecting this
        *before* sending lets a stale connection be replaced first, so even a
        mutating command is delivered exactly once on a fresh socket rather
        than failing or being unsafely replayed.
        """
        if not self.socket:
            return True
        try:
            self.socket.setblocking(False)
            try:
                return self.socket.recv(1, socket.MSG_PEEK) == b''
            except BlockingIOError:
                return False
            except Exception:
                return True
            finally:
                try:
                    self.socket.setblocking(True)
                except Exception:
                    pass
        except Exception:
            return True

    def send_command(self, command_type, params=None):
        """Send a command to the server and get the response.

        Reconnects and retries once if the cached socket has gone stale (for
        example, the QGIS plugin's server was stopped and started again).

        A dead peer is caught two ways: proactively, by peeking the socket
        before sending (so the connection is replaced *before* any bytes go
        out — safe even for mutating commands), and reactively, if the socket
        dies mid-request. In the reactive case, retrying is only safe when the
        command can't have been executed twice: either the send never
        completed (so QGIS never saw it) or the command has no side effects. A
        mutating command that failed *after* its bytes went out is not
        replayed, since QGIS may already have run it.
        """
        command = {
            "type": command_type,
            "params": params or {}
        }

        # Hold the lock for the full round-trip so concurrent tool calls can't
        # interleave their requests/replies on the shared socket.
        with self._lock:
            for attempt in range(2):
                # Proactively drop a socket the peer has already closed (e.g.
                # QGIS was restarted) so we reconnect *before* sending. This
                # heals even mutating commands, since they're then delivered
                # exactly once on a known-good socket.
                if self.socket and self._peer_has_closed():
                    logger.info("Cached QGIS connection was closed by the peer; reconnecting before send")
                    self.disconnect()

                if not self.socket and not self.connect():
                    return None

                sent = False
                try:
                    # Send the command
                    self.socket.sendall(json.dumps(command).encode('utf-8'))
                    sent = True

                    # Receive the response
                    response_data = b''
                    while True:
                        chunk = self.socket.recv(4096)
                        if not chunk:
                            # Peer closed the socket before a complete reply arrived.
                            raise ConnectionError("Connection closed by QGIS before a full response")
                        response_data += chunk

                        # Try to decode as JSON to see if it's complete
                        try:
                            json.loads(response_data.decode('utf-8'))
                            break  # Valid JSON, we have the full message
                        except (json.JSONDecodeError, UnicodeDecodeError):
                            continue  # Incomplete message (or a multibyte char split across recv boundaries) — keep receiving

                    # Parse and return the response
                    return json.loads(response_data.decode('utf-8'))

                except Exception as e:
                    # The socket is almost certainly dead; drop it so a retry
                    # reconnects to a freshly (re)started QGIS server.
                    logger.warning(f"Command '{command_type}' failed (attempt {attempt + 1}): {str(e)}")
                    self.disconnect()

                    # Only retry when replaying the command is safe: it never
                    # reached QGIS (send failed), or it has no side effects.
                    # Otherwise a mid-response failure could duplicate a
                    # non-idempotent operation, so surface the failure instead.
                    safe_to_retry = (not sent) or (command_type in _IDEMPOTENT_COMMANDS)
                    if attempt == 0 and safe_to_retry:
                        continue
                    return None

        return None

_qgis_connection = None

def get_qgis_connection():
    """Get or create a persistent Qgis connection.

    Staleness is not probed here — a zero-byte send can't detect a peer that
    has closed the socket. Instead, ``QgisMCPServer.send_command`` reconnects
    and retries when an actual command fails, so a cached-but-dead connection
    heals on its next use.
    """
    global _qgis_connection

    # Create a new connection if needed
    if _qgis_connection is None:
        _qgis_connection = QgisMCPServer(host="localhost", port=9876)
        if not _qgis_connection.connect():
            logger.error("Failed to connect to Qgis")
            _qgis_connection = None
            raise Exception("Could not connect to Qgis. Make sure the Qgis plugin is running.")
        logger.info("Created new persistent connection to Qgis")
    
    return _qgis_connection

@asynccontextmanager
async def server_lifespan(server: FastMCP) -> AsyncIterator[Dict[str, Any]]:
    """Manage server startup and shutdown lifecycle"""
    # We don't need to create a connection here since we're using the global connection
    # for resources and tools
    
    try:
        # Just log that we're starting up
        logger.info("QgisMCPServer server starting up")
        
        # Try to connect to Qgis on startup to verify it's available
        try:
            # This will initialize the global connection if needed
            qgis = get_qgis_connection()
            logger.info("Successfully connected to Qgis on startup")
        except Exception as e:
            logger.warning(f"Could not connect to Qgis on startup: {str(e)}")
            logger.warning("Make sure the Qgis addon is running before using Qgis resources or tools")
        
        # Return an empty context - we're using the global connection
        yield {}
    finally:
        # Clean up the global connection on shutdown
        global _qgis_connection
        if _qgis_connection:
            logger.info("Disconnecting from Qgis on shutdown")
            _qgis_connection.disconnect()
            _qgis_connection = None
        logger.info("QgisMCPServer server shut down")

mcp = FastMCP(
    "Qgis_mcp",
    description="Qgis integration through the Model Context Protocol",
    lifespan=server_lifespan
)

@mcp.tool()
def ping(ctx: Context) -> str:
    """Simple ping command to check server connectivity"""
    qgis = get_qgis_connection()
    result = qgis.send_command("ping")
    return json.dumps(result, indent=2)

@mcp.tool()
def get_qgis_info(ctx: Context) -> str:
    """Get QGIS information"""
    qgis = get_qgis_connection()
    result = qgis.send_command("get_qgis_info")
    return json.dumps(result, indent=2)

@mcp.tool()
def load_project(ctx: Context, path: str) -> str:
    """Load a QGIS project from the specified path."""
    qgis = get_qgis_connection()
    result = qgis.send_command("load_project", {"path": path})
    return json.dumps(result, indent=2)

@mcp.tool()
def create_new_project(ctx: Context, path: str) -> str:
    """Create a new project a save it"""
    qgis = get_qgis_connection()
    result = qgis.send_command("create_new_project", {"path": path})
    return json.dumps(result, indent=2)

@mcp.tool()
def get_project_info(ctx: Context) -> str:
    """Get current project information"""
    qgis = get_qgis_connection()
    result = qgis.send_command("get_project_info")
    return json.dumps(result, indent=2)

@mcp.tool()
def add_vector_layer(ctx: Context, path: str, provider: str = "ogr", name: str = None) -> str:
    """Add a vector layer to the project."""
    qgis = get_qgis_connection()
    params = {"path": path, "provider": provider}
    if name:
        params["name"] = name
    result = qgis.send_command("add_vector_layer", params)
    return json.dumps(result, indent=2)

@mcp.tool()
def add_raster_layer(ctx: Context, path: str, provider: str = "gdal", name: str = None) -> str:
    """Add a raster layer to the project."""
    qgis = get_qgis_connection()
    params = {"path": path, "provider": provider}
    if name:
        params["name"] = name
    result = qgis.send_command("add_raster_layer", params)
    return json.dumps(result, indent=2)

@mcp.tool()
def get_layers(ctx: Context) -> str:
    """Retrieve all layers in the current project."""
    qgis = get_qgis_connection()
    result = qgis.send_command("get_layers")
    return json.dumps(result, indent=2)

@mcp.tool()
def remove_layer(ctx: Context, layer_id: str) -> str:
    """Remove a layer from the project by its ID."""
    qgis = get_qgis_connection()
    result = qgis.send_command("remove_layer", {"layer_id": layer_id})
    return json.dumps(result, indent=2)

@mcp.tool()
def zoom_to_layer(ctx: Context, layer_id: str) -> str:
    """Zoom to the extent of a specified layer."""
    qgis = get_qgis_connection()
    result = qgis.send_command("zoom_to_layer", {"layer_id": layer_id})
    return json.dumps(result, indent=2)

@mcp.tool()
def get_layer_features(ctx: Context, layer_id: str, limit: int = 10) -> str:
    """Retrieve features from a vector layer with an optional limit."""
    qgis = get_qgis_connection()
    result = qgis.send_command("get_layer_features", {"layer_id": layer_id, "limit": limit})
    return json.dumps(result, indent=2)

@mcp.tool()
def execute_processing(ctx: Context, algorithm: str, parameters: dict) -> str:
    """Execute a processing algorithm with the given parameters."""
    qgis = get_qgis_connection()
    result = qgis.send_command("execute_processing", {"algorithm": algorithm, "parameters": parameters})
    return json.dumps(result, indent=2)


@mcp.tool()
def save_project(ctx: Context, path: str = None) -> str:
    """Save the current project to the given path, or to the current project path if not specified."""
    qgis = get_qgis_connection()
    params = {}
    if path:
        params["path"] = path
    result = qgis.send_command("save_project", params)
    return json.dumps(result, indent=2)


@mcp.tool()
def render_map(ctx: Context, path: str, width: int = 800, height: int = 600) -> str:
    """Render the current map view to an image file with the specified dimensions."""
    qgis = get_qgis_connection()
    result = qgis.send_command("render_map", {"path": path, "width": width, "height": height})
    return json.dumps(result, indent=2)


@mcp.tool()
def execute_code(ctx: Context, code: str) -> str:
    """Execute arbitrary PyQGIS code provided as a string."""
    qgis = get_qgis_connection()
    result = qgis.send_command("execute_code", {"code": code})
    return json.dumps(result, indent=2)



def main():
    """Run the MCP server"""
    mcp.run()

if __name__ == "__main__":
    main()
