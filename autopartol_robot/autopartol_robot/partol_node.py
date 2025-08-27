import rclpy
from geometry_msgs.msg import PoseStamped
from nav2_simple_commander.robot_navigator import BasicNavigator
from tf2_ros import TransformListener, Buffer
from tf_transformations import quaternion_from_euler
import rclpy.time
from autopatol_interfaces.srv import SpeechText   # ✅ 改为 autopatrol_interfaces
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2


class PartolNode(BasicNavigator):
    def __init__(self, node_name='partol_robot'):
        super().__init__(node_name)

        # 声明相关参数
        self.declare_parameter('initial_point', [0.0, 0.0, 0.0])
        self.declare_parameter('target_points', [0.0, 0.0, 0.0, 1.0, 1.0, 1.57])
        self.declare_parameter('image_save_path', '')

        self.initial_point_ = self.get_parameter('initial_point').value
        self.target_points_ = self.get_parameter('target_points').value
        self.image_save_path_ = self.get_parameter('image_save_path').value

        # 创建语音服务客户端
        self.speech_client_ = self.create_client(SpeechText, 'speech_text')

        # 图像订阅
        self.cv_bridge_ = CvBridge()
        self.latest_img_ = None
        self.img_sub_ = self.create_subscription(
            Image, '/camera_sensor/image_raw', self.image_callback, 1
        )

        # TF buffer + listener
        self.buffer_ = Buffer()
        self.listener_ = TransformListener(self.buffer_, self)

    def image_callback(self, msg):
        """保存最新图像"""
        self.latest_img_ = msg

    def record_image(self):
        """保存当前图像"""
        if self.latest_img_ is not None:
            pose = self.get_current_pose()
            cv_image = self.cv_bridge_.imgmsg_to_cv2(self.latest_img_)
            cv2.imwrite(
                f'{self.image_save_path_}img_{pose.translation.x:3.2f}_{pose.translation.y:3.2f}.png',
                cv_image
            )

    def get_pose_by_xyyaw(self, x, y, yaw):
        """根据 x, y, yaw 生成 PoseStamped"""
        pose = PoseStamped()
        pose.header.frame_id = 'map'
        pose.pose.position.x = x
        pose.pose.position.y = y
        quat = quaternion_from_euler(0, 0, yaw)
        pose.pose.orientation.x = quat[0]
        pose.pose.orientation.y = quat[1]
        pose.pose.orientation.z = quat[2]
        pose.pose.orientation.w = quat[3]
        return pose

    def init_robot_pose(self):
        """初始化机器人位姿"""
        self.initial_point_ = self.get_parameter('initial_point').value
        init_pose = self.get_pose_by_xyyaw(
            self.initial_point_[0], self.initial_point_[1], self.initial_point_[2]
        )
        self.setInitialPose(init_pose)
        self.waitUntilNav2Active()

    def get_target_points(self):
        """通过参数获取目标点集合"""
        points = []
        self.target_points_ = self.get_parameter('target_points').value
        for index in range(int(len(self.target_points_) / 3)):
            x = self.target_points_[index * 3]
            y = self.target_points_[index * 3 + 1]
            yaw = self.target_points_[index * 3 + 2]
            points.append([x, y, yaw])
            self.get_logger().info(f"获取到目标点{index} -> {x}, {y}, {yaw}")
        return points

    def nav_to_pose(self, target_point):
        """导航到目标点"""
        self.goToPose(target_point)
        while not self.isTaskComplete():
            feedback = self.getFeedback()
            if feedback is not None:
                self.get_logger().info(f'剩余距离: {feedback.distance_remaining}')
        result = self.getResult()
        self.get_logger().info(f"导航结果: {result}")

    def get_current_pose(self):
        """获取机器人当前位姿"""
        while rclpy.ok():
            try:
                result = self.buffer_.lookup_transform(
                    'map',
                    'base_footprint',
                    rclpy.time.Time(seconds=0.0),
                    rclpy.time.Duration(seconds=1.0),
                )
                transform = result.transform
                self.get_logger().info(f"平移 {transform.translation}")
                return transform
            except Exception as e:
                self.get_logger().warn(f'获取坐标变换失败原因: {str(e)}')

    def speech_text(self, text):
        """调用语音合成服务"""
        while not self.speech_client_.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('语音合成服务未上线, 等待中...')

        request = SpeechText.Request()
        request.text = text
        future = self.speech_client_.call_async(request)
        rclpy.spin_until_future_complete(self, future)

        if future.result() is not None:
            response = future.result()
            if response.result:
                self.get_logger().info(f'语音合成成功: {text}')
            else:
                self.get_logger().warn(f'语音合成失败: {text}')
        else:
            self.get_logger().error(f'语音合成请求失败: {text}')


def main():
    rclpy.init()
    partol = PartolNode()
    partol.speech_text('正在初始化位置')
    partol.init_robot_pose()
    partol.speech_text('初始化位置完成')

    while rclpy.ok():
        points = partol.get_target_points()
        for point in points:
            x, y, yaw = point
            target_pose = partol.get_pose_by_xyyaw(x, y, yaw)
            partol.speech_text(f'正在前往目标点 {x}, {y}')
            partol.nav_to_pose(target_pose)
            partol.speech_text(f'已到达目标点 {x}, {y}, 正在记录图像')
            partol.record_image()
            partol.speech_text('记录图像完成')
