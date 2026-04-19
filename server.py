import socket
import os
import struct

class Server():
    host = '0.0.0.0'
    port = 8080
    buffer_size = 4096
    MAX_FILE_SIZE = 100 * 1024 * 1024
    MAX_STRING_SIZE = 1 * 1024 * 1024

    def __init__(self, ):
        self.is_running = False


    def shutdown_server(self):
        if self.server_socket:
            self.server_socket.close()
            print(f"Server at port {Server.port} has been shut down.")
            self.is_running = False


    # To be overwritten by a child class
    def run_server(self):
        """
        Start the server and wait for connection
        """
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.bind((Server.host, Server.port))
        self.server_socket.listen()
        self.is_running = True
        print(f"Server listening on port {Server.port}...")


    def receive_int(self, conn):
        try:
            buf = b''
            while len(buf) < 4:
                data = conn.recv(4 - len(buf))
                if not data:
                    return None
                buf += data
            num = struct.unpack('!I', buf)[0]
            return num
        except Exception as e:
            print(f"Error receiving int: {e}")
            return None


    def receive_string(self, conn):
        try:
            string_size = self.receive_int(conn)
            if string_size is None:
                return None
            if string_size > Server.MAX_STRING_SIZE:
                print(f"String size {string_size} exceeds maximum ({Server.MAX_STRING_SIZE})")
                return None

            buf = b''
            while len(buf) < string_size:
                data = conn.recv(min(Server.buffer_size, string_size - len(buf)))
                if not data:
                    return None
                buf += data
            return buf.decode()
        except Exception as e:
            print(f"Error receiving string: {e}")
            return None


    def _recv_exact(self, conn, num_bytes):
        """Receive exactly num_bytes from conn, looping as needed."""
        buf = b''
        while len(buf) < num_bytes:
            data = conn.recv(min(Server.buffer_size, num_bytes - len(buf)))
            if not data:
                return None
            buf += data
        return buf


    def receive_file(self, conn, dir_path, name=None, file_type=".json"):
        """
        Returns filename received
        """
        try:
            file_size = self.receive_int(conn)
            if file_size is None:
                return None
            if file_size > Server.MAX_FILE_SIZE:
                print(f"File size {file_size} exceeds maximum ({Server.MAX_FILE_SIZE})")
                self._drain_bytes(conn, file_size)
                return None
            filename_size = self.receive_int(conn)
            if filename_size is None:
                return None
            filename_buf = self._recv_exact(conn, filename_size)
            if filename_buf is None:
                print("Client disconnected during filename receive.")
                return None
            filename = filename_buf.decode()

            filename = os.path.basename(filename)  # Convert abs path to just the file name
            if name != None:
                file_path = os.path.join(dir_path, name + file_type).replace('\\', '/')
            else:
                file_path = os.path.join(dir_path, filename).replace('\\', '/')

            temp_path = file_path + ".tmp"
            try:
                with open(temp_path, 'wb') as file:
                    remaining_size = file_size
                    while remaining_size > 0:
                        data = conn.recv(min(Server.buffer_size, remaining_size))
                        if not data:
                            print("Client disconnected during file transfer.")
                            os.remove(temp_path)
                            return None
                        file.write(data)
                        remaining_size -= len(data)
                os.replace(temp_path, file_path)
            except Exception:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                raise
            return filename
        except Exception as e:
            print(f"Error receiving file: {e}")
            return None


    def discard_string(self, conn):
        """Read a string from the wire and discard it."""
        self.receive_string(conn)


    def discard_file(self, conn):
        """Read a file from the wire and discard it, keeping protocol in sync."""
        file_size = self.receive_int(conn)
        if file_size is None:
            return
        filename_size = self.receive_int(conn)
        if filename_size is None:
            return
        self._drain_bytes(conn, filename_size)
        self._drain_bytes(conn, file_size)


    def _drain_bytes(self, conn, num_bytes):
        """Read and discard num_bytes from the connection."""
        remaining = num_bytes
        while remaining > 0:
            data = conn.recv(min(Server.buffer_size, remaining))
            if not data:
                return
            remaining -= len(data)


    def _utf8len(self, s):
        return len(s.encode('utf-8'))



    def _send_int(self, conn, n):
        """
        Function for sending server acknowledgement to client
        """
        # Pack the integer as a 4-byte big-endian format
        val = struct.pack('!I', n)
        conn.sendall(val)


    # send a single string s to server
    def _send_string(self, conn, s):
        """
        Function for sending server acknowledgement to client
        """
        if not conn:
            print("Client not connected.")

        try:
            self._send_int(conn, self._utf8len(s))        # send the length of s in bytes
            conn.sendall(s.encode())
        except Exception as e:
            print(f"Error sending server acknowledgement: {e}")


    def _send_server_ack(self, conn, msg):
        try:
            s = f"[Server acknowledgement]: {msg}"
            print(s)
            self._send_string(conn, s)
        except Exception as e:
            print(f"Error sending server acknowledgement: {e}")
