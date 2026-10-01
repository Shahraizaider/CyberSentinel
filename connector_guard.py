"""Stop the connector when its owning dashboard process closes the control pipe."""
import subprocess
import sys
import threading


def main():
    connector = subprocess.Popen(sys.argv[1:],stdin=subprocess.DEVNULL,
                                 stdout=sys.stdout,stderr=sys.stderr,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
    def wait_for_owner():
        # EOF also arrives if the dashboard is forcibly stopped or crashes.
        sys.stdin.buffer.read(1)
        if connector.poll() is None:
            connector.terminate()
    threading.Thread(target=wait_for_owner,daemon=True).start()
    return connector.wait()


if __name__=='__main__':
    raise SystemExit(main())
