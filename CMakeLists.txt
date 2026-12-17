cmake_minimum_required(VERSION 3.0.2)
project(bebop_visual_localization)

find_package(catkin REQUIRED COMPONENTS
  bebop_msgs
  cv_bridge
  geometry_msgs
  image_transport
  nav_msgs
  rospy
  sensor_msgs
  std_msgs
)

catkin_package(
  CATKIN_DEPENDS
    bebop_msgs
    cv_bridge
    geometry_msgs
    image_transport
    nav_msgs
    rospy
    sensor_msgs
    std_msgs
)

catkin_install_python(PROGRAMS
  scripts/localization_node.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)