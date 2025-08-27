cmake_minimum_required(VERSION 3.8)
project(autopatol_interfaces)



# find dependencies
find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "srv/SpeechText.srv"
  
)

ament_package()
