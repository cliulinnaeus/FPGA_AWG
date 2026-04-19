# QICK-AWG Wire Protocol Specification

## 1. Overview

The QICK-AWG server communicates with clients over a custom binary TCP protocol. The protocol is synchronous request-response: the client sends a command with parameters, then waits for exactly one server acknowledgement before sending the next command.

The protocol uses only basic TCP socket primitives (connect, send, recv, close) and simple binary encoding, so a client can be implemented in any language that supports TCP sockets.

## 2. Transport

- **Protocol**: TCP
- **Default port**: 1234
- **Server bind address**: 0.0.0.0 (all interfaces)
- **Connection model**: Single persistent connection. The server accepts one client at a time. After a client disconnects, the server resumes listening for the next connection.
- **Lifecycle**: Client connects, sends commands in a loop, disconnects by closing the socket.

## 3. Primitive Types

All multi-byte integers are unsigned and encoded in **big-endian** (network byte order).

### uint32

A 4-byte unsigned integer in big-endian byte order.

```
Byte:  [0]    [1]    [2]    [3]
       MSB                   LSB
```

### string

A length-prefixed UTF-8 string.

```
+-------------------+-----------------------------+
| uint32: byte_len  | byte_len bytes of UTF-8     |
+-------------------+-----------------------------+
```

`byte_len` is the length of the UTF-8 encoded payload in bytes (not characters).

### file

A length-prefixed file with metadata.

```
+-------------------+---------------------+-------------------+-------------------+
| uint32: file_size | uint32: name_len    | name_len bytes    | file_size bytes   |
|                   |                     | (filename, UTF-8) | (file content)    |
+-------------------+---------------------+-------------------+-------------------+
```

- `file_size`: total size of the file content in bytes
- `name_len`: length of the filename string in bytes
- filename: the original filename (informational only; the server uses the `name` parameter from the command, not this filename)
- file content: raw bytes of the file, sent/received in chunks (typically 4096 bytes)

### server_ack

A `string` whose content always begins with the prefix `[Server acknowledgement]: ` followed by a message. This is the server's response to every command.

```
Example content: "[Server acknowledgement]: File received successfully."
```

## 4. Message Exchange Pattern

Every command follows this strict sequence:

```
Client --> Server:  string(COMMAND_NAME)
Client --> Server:  [zero or more parameters, depending on command]
Server --> Client:  server_ack
```

Rules:
- The client MUST wait for the server_ack before sending the next command.
- The server MUST send exactly one server_ack per command.
- There is no pipelining or out-of-order execution.

## 5. Command Reference

### Upload Commands

These commands upload a file to the server. All require the server to be in "listening" state.

| Command | Sequence |
|---------|----------|
| `UPLOAD_WAVEFORM_CFG` | string("UPLOAD_WAVEFORM_CFG") + string(name) + file --> server_ack |
| `UPLOAD_ENVELOPE_DATA` | string("UPLOAD_ENVELOPE_DATA") + string(name) + file --> server_ack |
| `UPLOAD_PROGRAM` | string("UPLOAD_PROGRAM") + string(name) + file --> server_ack |

- `name`: a logical identifier for the uploaded resource (e.g., "X", "half_circle", "XY8")
- `file`: the file content (.json for waveforms/programs, .csv for envelopes)

### Delete Commands

| Command | Sequence |
|---------|----------|
| `DELETE_WAVEFORM_CFG` | string("DELETE_WAVEFORM_CFG") + string(name) --> server_ack |
| `DELETE_ENVELOPE_DATA` | string("DELETE_ENVELOPE_DATA") + string(name) --> server_ack |
| `DELETE_PROGRAM` | string("DELETE_PROGRAM") + string(name) --> server_ack |
| `DELETE_ALL_WAVEFORM_CFG` | string("DELETE_ALL_WAVEFORM_CFG") --> server_ack |
| `DELETE_ALL_ENVELOPE_DATA` | string("DELETE_ALL_ENVELOPE_DATA") --> server_ack |
| `DELETE_ALL_PROGRAMS` | string("DELETE_ALL_PROGRAMS") --> server_ack |

### Control Commands

| Command | Sequence |
|---------|----------|
| `SET_TRIGGER_MODE` | string("SET_TRIGGER_MODE") + string(mode) --> server_ack |
| `START_PROGRAM` | string("START_PROGRAM") + string(name) --> server_ack |
| `STOP_PROGRAM` | string("STOP_PROGRAM") --> server_ack |

- `mode`: either `"internal"` or `"external"`
- `name`: the name of a previously uploaded program

### Query Commands

| Command | Sequence |
|---------|----------|
| `GET_WAVEFORM_LIST` | string("GET_WAVEFORM_LIST") --> server_ack |
| `GET_ENVELOPE_LIST` | string("GET_ENVELOPE_LIST") --> server_ack |
| `GET_PROGRAM_LIST` | string("GET_PROGRAM_LIST") --> server_ack |
| `GET_STATE` | string("GET_STATE") --> server_ack |

The ack message contains the requested data as a human-readable string (e.g., `"Current waveform list: ['X', 'Y']"`).

## 6. Wire Examples

All values shown in hexadecimal. `|` separates logical fields.

### Example 1: STOP_PROGRAM (command only)

Client sends:
```
00 00 00 0C | 53 54 4F 50 5F 50 52 4F 47 52 41 4D
^^^^^^^^^^^   ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
uint32: 12    "STOP_PROGRAM" (12 UTF-8 bytes)
```

Server responds:
```
00 00 00 3D | 5B 53 65 72 76 65 72 20 ... 69 6E 67 2E 2E 2E
^^^^^^^^^^^   ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
uint32: 61    "[Server acknowledgement]: Program is stopped. Server resumes listening..."
```

### Example 2: DELETE_WAVEFORM_CFG (command + string parameter)

Client sends:
```
# Command string
00 00 00 14 | 44 45 4C 45 54 45 5F 57 41 56 45 46 4F 52 4D 5F 43 46 47
^^^^^^^^^^^   ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
uint32: 20    "DELETE_WAVEFORM_CFG" (20 UTF-8 bytes... note: actually 19 bytes)

# Name parameter
00 00 00 01 | 58
^^^^^^^^^^^   ^^
uint32: 1     "X" (1 UTF-8 byte)
```

Server responds with a server_ack string.

### Example 3: UPLOAD_WAVEFORM_CFG (command + string + file)

Client sends:
```
# Command string: "UPLOAD_WAVEFORM_CFG"
00 00 00 13 | 55 50 4C 4F 41 44 5F 57 41 56 45 46 4F 52 4D 5F 43 46 47

# Name parameter: "X"
00 00 00 01 | 58

# File primitive:
00 00 00 5A | 00 00 00 06 | 58 2E 6A 73 6F 6E | <90 bytes of file content>
^^^^^^^^^^^   ^^^^^^^^^^^   ^^^^^^^^^^^^^^^^^^   ^^^^^^^^^^^^^^^^^^^^^^^^^^^
file_size:90  name_len:6    "X.json"             JSON file bytes
```

Server responds with a server_ack string.

## 7. Server States

The server operates in two states:

- **listening**: Accepts all commands (uploads, deletes, queries, control).
- **firing**: Only accepts `STOP_PROGRAM`, `GET_STATE`, and query commands. Upload and delete commands are rejected with an error in the ack message.

Transitions:
- `START_PROGRAM` moves from listening --> firing
- `STOP_PROGRAM` moves from firing --> listening

## 8. Error Handling

There is no separate error framing. Errors are communicated inside the ack message string. Examples:

- `"[Server acknowledgement]: Can't receive file: current AWG state is firing."`
- `"[Server acknowledgement]: Program XY8 is not found in program list."`
- `"[Server acknowledgement]: Compilation Error: ..."`
- `"[Server acknowledgement]: Unknown command: FOO"`

The client should inspect the ack string to determine success or failure.

## 9. Implementation Notes

1. **recv() may return partial data.** TCP is a stream protocol. A single `recv()` call may return fewer bytes than requested. Implementations MUST loop until the expected number of bytes has been received.

2. **Use sendall() or equivalent.** When sending data, use a function that guarantees all bytes are transmitted (e.g., Python's `socket.sendall()`, or a send loop in C).

3. **The filename in file uploads is informational.** The server ignores it and uses the `name` parameter from the command string to determine the storage path.

4. **File content is raw bytes.** For .json files, this is UTF-8 encoded JSON. For .csv envelope files, this is UTF-8 encoded CSV with one integer value per row.

5. **One command at a time.** Do not send a new command before receiving the ack for the previous one. The protocol has no support for multiplexing or request IDs.
