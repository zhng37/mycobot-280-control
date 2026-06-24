"""
机械臂交互控制台
输入数字选择要执行的动作
"""

from robot_actions import RobotArm


def show_menu():
    print("\n" + "=" * 40)
    print("        myCobot 280 动作控制台")
    print("=" * 40)
    print("  1  │ 归零复位")
    print("  2  │ 待机姿态（折叠收起）")
    print("  3  │ 观测姿态")
    print("  4  │ 扫描旋转")
    print("  5  │ 关节 2 摇摆")
    print("  6  │ 点头")
    print("  7  │ 摇头")
    print("  8  │ 打印当前关节角度")
    print("  0  │ 退出")
    print("-" * 40)


def main():
    robot = RobotArm()

    try:
        robot.connect()
    except Exception as e:
        print(f"[错误] 连接失败: {e}")
        print("请检查机械臂 IP 地址和网络连接后重试。")
        return

    # 动作映射表
    actions = {
        "1": ("归零复位", lambda: robot.reset()),
        "2": ("待机姿态", lambda: robot.rest_pose()),
        "3": ("观测姿态", lambda: robot.observe_pose()),
        "4": ("扫描旋转", lambda: robot.scan_rotate()),
        "5": ("关节 2 摇摆", lambda: robot.shake_joint(joint_id=2, angle=50, rounds=3)),
        "6": ("点头",     lambda: robot.nod()),
        "7": ("摇头",     lambda: robot.shake_head()),
        "8": ("打印角度", lambda: robot.print_angles()),
    }

    while True:
        show_menu()
        choice = input("请输入动作编号: ").strip()

        if choice == "0":
            print(" 再见！")
            break

        if choice in actions:
            name, action = actions[choice]
            print(f"\n▶ 执行: {name}")
            try:
                action()
            except Exception as e:
                print(f"[错误] 动作执行失败: {e}")
        else:
            print(f"[提示] 无效输入 '{choice}'，请重新选择。")

    # 退出前释放舵机
    robot.disconnect()


if __name__ == "__main__":
    main()
