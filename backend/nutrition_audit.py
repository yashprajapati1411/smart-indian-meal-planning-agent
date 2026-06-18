import os

def main():
    home = os.path.expanduser("~")
    pgpass_path = os.path.join(home, ".pgpass")
    print(f"Checking pgpass at: {pgpass_path}")
    if os.path.exists(pgpass_path):
        print(".pgpass exists!")
        with open(pgpass_path, "r") as f:
            print(f.read())
    else:
        print(".pgpass does not exist.")

if __name__ == '__main__':
    main()
