import time
  
class LX225BusServo:
  def __init__(self,uart,sys_time_sleep=0.001):
    """
    uart:UART(波特率115200)
    sys_time_sleep:系统延时(越小越快，但太快容易出错)
    """
    self.uart = uart
    self.sys_time_sleep = sys_time_sleep


  def check_sum(self, data):
    """
    计算校验和
    """
    check_sum = 0
    for i in data:
        check_sum += i
    # 取最低的一个字节
    check_sum = check_sum & 0xFF
    # 取反
    check_sum = ~check_sum & 0xFF
    return check_sum
  
  def send_command(self, data):
    """
    发送指令
    """
    # 指令头
    header = [0x55, 0x55]
    # 校验和
    check_sum = self.check_sum(data)
    # 发送数据
    #print("[发送原始数据] " + ', '.join(f'0x{b:02x}' for b in header + data + [check_sum]))
    self.uart.write(bytearray(header + data + [check_sum]))
    #self.uart.readall()#清空缓冲区
    # 等待回应
    time.sleep(self.sys_time_sleep)
    try:
      response = self.uart.readall()
    except:
      response = self.uart.read()
    return response
  
  def get_servo_id(self, id=0xfe):
    """
    获取指定舵机ID(舵机是否存在)0xfe:查询所有舵机
    id:舵机ID
    """
    data = [id,0x03,0x0e]
    response = self.send_command(data)
    if len(response) == 13:
        return response[8]
    else:
        return False
  
  def rename_servo(self, id=0xfe, new_id = 0x00):
    """
    重命名舵机ID
    id:舵机ID
    new_id:新舵机ID
    """
    data = [id,0x04,0x0d,new_id]
    response = self.send_command(data)
    return response
  
  def set_angle(self, id=0xfe, angle=500, time=500):
    """
    设置舵机角度
    id:舵机ID
    angle:角度值(推荐0-1000)
    time:转动时间(推荐0-30000)
    """
    angle_low = angle & 0xFF
    angle_high = (angle >> 8) & 0xFF
    time_low = time & 0xFF
    time_high = (time >> 8) & 0xFF
    data = [id,0x07,0x01,angle_low,angle_high,time_low,time_high]
    response = self.send_command(data)
    return response
  
  def set_speed(self, id=0xfe, speed=0,mode=1):
    """
    设置舵机电机模式转速
    id:舵机ID
    speed:转速值(推荐-50~50)
    """
    if speed < 0:
        speed += 0x10000  # 将负数转换为补码表示
    speed_low = speed & 0xFF
    speed_high = (speed >> 8) & 0xFF
    if(mode):
      data = [id,0x07,0x1d,0x01,0x01,speed_low,speed_high]
    else:
      data = [id,0x07,0x1d,0x00,0x01,speed_low,speed_high]
    response = self.send_command(data)
    
    return response
  
  def set_mission_angle(self, id=0xfe, angle=500, time=500):
    """
    设置舵机角度(与set_angle相似,但需要mission_launch来激活)
    id:舵机ID
    angle:角度值(推荐0-1000)
    time:转动时间(推荐0-30000)
    """
    angle_low = angle & 0xFF
    angle_high = (angle >> 8) & 0xFF
    time_low = time & 0xFF
    time_high = (time >> 8) & 0xFF
    data = [id,0x07,0x07,angle_low,angle_high,time_low,time_high]
    response = self.send_command(data)
    return response
  
  def mission_launch(self, id=0xfe):
    """
    启动舵机转动
    id:舵机ID
    """
    data = [id,0x03,0x0b]
    response = self.send_command(data)
    return response
  
  def get_vin(self,id=0xfe):
    """
    获取舵机电压
    id:舵机ID
    """
    data = [id,0x03,0x1b]
    response = self.send_command(data)
    if len(response) == 14:
      Vin = (response[12] << 8) + response[11]
      return Vin
    else:
      return None
  
  def get_temp(self,id=0xfe):
    """
    获取舵机温度
    id:舵机ID
    """
    data = [id,0x03,0x1a]
    response = self.send_command(data)
    if len(response) == 13:
      temp = response[11]
      return temp
    else:
      return None
  
  def servo_off(self,id=0xfe):
    """
    关闭舵机
    id:舵机ID
    """
    data = [id,0x04,0x1f,0x00]
    response = self.send_command(data)
    return response
  def servo_on(self,id=0xfe):
    """
    开启舵机
    id:舵机ID
    """
    data = [id,0x04,0x1f,0x01]
    response = self.send_command(data)
    return response
  
  def read_angle(self,id=0xfe):
    """
    读取舵机角度
    id:舵机ID
    """
    data = [id,0x03,0x1c]
    response = self.send_command(data)
    if len(response) == 14:
      angle = (response[12] << 8) + response[11]
      return angle
    else:
      return None



















