import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.smart_enroll import record_robust_face


def main():
    name = input("请输入姓名/face_id: ").strip()
    record_robust_face(name)


if __name__ == "__main__":
    main()
