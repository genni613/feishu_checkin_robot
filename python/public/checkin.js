// 免登相关代码

// 标记是否已完成 JSSDK config 鉴权
let jsApiConfigured = false;

/**
 * 初始化 JSSDK config 鉴权
 * 只需要调用一次，之后所有 API 都可以使用了
 */
function initJsApiConfig() {
  return new Promise((resolve, reject) => {
    if (jsApiConfigured) {
      console.log('JSSDK config 已完成，跳过');
      resolve();
      return;
    }

    console.log('开始初始化 JSSDK config...');

    // 获取当前页面 URL（去掉 # 后面的部分）
    const url = window.location.href.split('#')[0];
    console.log('当前页面 URL:', url);

    // 获取服务端生成的 config 配置（传递 URL）
    fetch(`/get_jsapi_config?url=${encodeURIComponent(url)}`)
      .then(res => res.json())
      .then(config => {
        if (config.error) {
          console.error('获取 JSSDK config 失败:', config.error);
          reject(new Error(config.error));
          return;
        }

        console.log('获取到 JSSDK config:', config);

        // 调用 h5sdk.config 完成鉴权
        window.h5sdk.config({
          appId: config.appId,
          timestamp: config.timestamp,
          nonceStr: config.nonceStr,
          signature: config.signature,
          jsApiList: config.jsApiList
        });

        // 监听 config 成功事件
        window.h5sdk.ready(() => {
          console.log('JSSDK config 鉴权成功');
          jsApiConfigured = true;
          resolve();
        });

        // 监听 config 失败事件
        window.h5sdk.error((err) => {
          console.error('JSSDK config 鉴权失败:', err);
          reject(new Error('JSSDK config 鉴权失败'));
        });
      })
      .catch(err => {
        console.error('获取 JSSDK config 失败:', err);
        reject(err);
      });
  });
}

/**
 * 获取当前地理位置（飞书 H5 网页应用）
 * 返回 Promise，解析为包含经纬度的对象
 */
function getCurrentPosition() {
  return new Promise((resolve, reject) => {
    // 检查是否在飞书环境中
    if (!window.h5sdk) {
      console.warn('不在飞书环境中，使用 Web API');
      // 降级到 Web API
      getCurrentPositionWeb().then(resolve).catch(reject);
      return;
    }

    console.log('使用飞书 H5 API 获取位置...');

    // 先完成 JSSDK config 鉴权
    initJsApiConfig()
      .then(() => {
        console.log('JSSDK config 已完成，开始获取位置');

        // ✅ 直接调用 tt.getLocation（不嵌套 ready）
        // initJsApiConfig() 已经监听了 ready 事件，这里可以直接调用
        console.log('调用 tt.getLocation');

        tt.getLocation({
          type: 'gcj02',  // 使用国测局坐标系
          accuracy: 'best',  // 最高精度
          timeout: 10,  // 10秒超时
          cacheTimeout: 0,  // 不使用缓存
          success(res) {
            console.log('地理位置获取成功:', res);
            resolve({
              coords: {
                  latitude: res.latitude,
                  longitude: res.longitude,
                  accuracy: res.accuracy,
                  horizontalAccuracy: res.horizontalAccuracy
                },
                timestamp: res.timestamp
              });
            },
            fail(err) {
              console.error('地理位置获取失败:', err);
              let errorMsg = err.errMsg || '获取位置失败';

              // 根据错误码判断错误类型
              if (err.errno === 10003 || err.errCode === 10003) {
                errorMsg = '需要位置权限才能签到，请允许飞书访问您的位置信息';
              } else if (err.errno === 105 || err.errCode === 105) {
                errorMsg = '登录态已失效，请刷新页面重试';
              }

              reject({
                code: err.errno || err.errCode,
                message: errorMsg
              });
            }
          });
      })
      .catch(err => {
        console.error('JSSDK config 初始化失败:', err);
        // 降级到 Web API
        console.warn('降级使用 Web API');
        getCurrentPositionWeb().then(resolve).catch(reject);
      });
  });
}

/**
 * 获取当前地理位置（Web 标准API，作为备用方案）
 * 返回 Promise，解析为 GeolocationPosition 对象
 */
function getCurrentPositionWeb() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject({
        code: 0,
        message: '浏览器不支持地理定位'
      });
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (position) => {
        console.log('地理位置获取成功 (Web API):', position);
        resolve(position);
      },
      (error) => {
        console.error('地理位置获取失败:', error);
        reject(error);
      },
      {
        enableHighAccuracy: true,  // 高精度定位
        timeout: 10000,  // 10秒超时
        maximumAge: 0  // 不使用缓存位置
      }
    );
  });
}

function apiAuth() {
  if (!window.h5sdk) {
    console.log('invalid h5sdk');
    alert('请在飞书中打开');
    return
  }

  fetch(`/get_appid`).then(response1 => response1.json().then(res1 => {
    console.log("get appid succeed: ", res1.appid);
    window.appId = res1.appid;  // 保存 app_id 到全局变量
    window.h5sdk.error(err => {
      throw('h5sdk error:', JSON.stringify(err));
    });
    window.h5sdk.ready(() => {
      console.log("window.h5sdk.ready");
      tt.requestAccess({
        appID: res1.appid,
        scopeList: [],
        success(res) {
          console.log("getAuthCode succeed");
          fetch(`/callback?code=${res.code}`)
            .then(response2 => response2.json())
            .then(res2 => {
              console.log("getUserInfo succeed");
              showUser(res2);
            })
            .catch(function (e) { console.error(e) });
        },
        fail(err) {
          console.log(`getAuthCode failed, err:`, JSON.stringify(err));
          showMessage('免登失败，请重试', 'error');
        }
      })
    })
  })).catch(function (e) {
    console.error(e)
  })
}

function showUser(res) {
  console.log("=== showUser 被调用 ===");
  window.userInfo = res;
  initCheckinPage();
}

async function initCheckinPage() {
  console.log('=== initCheckinPage 被调用 ===');
  if (window.userInfo && window.userInfo.name) {
    $('#userName').text(window.userInfo.name);
  }

  // 先检查签到状态，再决定是否加载预览信息
  await checkCheckinStatus();

  // 只有未签到时才加载座位预览信息
  if (!$('#checkinBtn').prop('disabled')) {
    await loadSeatInfo();
  }

  $('#checkinBtn').on('click', handleCheckin);
}

/**
 * 加载用户的座位信息（签到前）
 */
async function loadSeatInfo() {
  try {
    console.log('开始获取座位信息...');
    const response = await $.ajax({
      url: '/seat-info',
      method: 'GET'
    });
    console.log('座位信息获取结果:', response);

    if (response.has_seat) {
      // 有座位信息，显示座位预览卡片
      $('#previewSeatNum').text(response.seat_num);

      if (response.banquet_num) {
        $('#previewBanquetNum').text(response.banquet_num + '桌');
        $('#banquetNumRow').show();
      } else {
        $('#banquetNumRow').hide();
      }

      // 显示座位预览卡片
      $('#seatPreviewCard').slideDown();
    } else {
      // 无座位信息
      console.log('未查询到座位信息');
      $('#seatPreviewCard').hide();
    }
  } catch (error) {
    console.error('获取座位信息失败:', error);
    // 获取座位信息失败不影响签到流程，隐藏预览卡片
    $('#seatPreviewCard').hide();
  }
}

async function checkCheckinStatus() {
  try {
    const response = await $.ajax({
      url: '/checkin/status',
      method: 'GET'
    });
    console.log('签到状态检查结果:', response);
    if (response.checked_in) {
      // 已签到状态 - 隐藏座位预览卡片，显示完整签到信息
      $('#seatPreviewCard').hide();
      showCheckinInfo(response);
      $('#checkinBtn').prop('disabled', true);
      $('#btnText').text('已签到');
    } else {
      enableCheckinButton();
    }
  } catch (error) {
    console.error('检查签到状态失败:', error);
    enableCheckinButton();
  }
}

async function handleCheckin() {
  console.log('=== handleCheckin 被调用 ===');
  const $btn = $('#checkinBtn');
  const $btnText = $('#btnText');
  const $btnIcon = $('#btnIcon');

  // 禁用按钮
  $btn.prop('disabled', true);
  $btnText.text('正在获取位置...');
  $btnIcon.html('<svg viewBox="0 0 24 24"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/></svg>');

  // 获取地理位置
  let latitude, longitude;
  try {
    console.log('开始获取地理位置...');
    //showMessage('正在获取位置信息...', 'info');

    // ✅ 添加按钮加载效果
    const $btn = $('#checkinBtn');
    $btn.addClass('loading');
    $btnText.text('正在获取位置...');
    $btnIcon.html('<svg class="spin-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/></svg>');

    const position = await getCurrentPosition();
    latitude = position.coords.latitude;
    longitude = position.coords.longitude;
    console.log(`获取到位置: 纬度=${latitude}, 经度=${longitude}`);

    // 清除提示信息
    $('#statusMessage').removeClass('show').hide();
    $btnText.text('正在签到...');
    // ✅ 移除加载效果
    $btn.removeClass('loading');
    $btnIcon.html('<svg viewBox="0 0 24 24"><path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z"/></svg>');
  } catch (error) {
    console.error('获取位置失败:', error);
    $btn.prop('disabled', false);
    $btnText.text('立即签到');

    let errorMsg = '获取位置失败，请重试';

    // 根据错误类型显示不同的提示
    if (error.code === 1 || error.message && error.message.includes('位置权限')) {
      // 用户拒绝权限
      errorMsg = '需要位置权限才能签到。请在飞书设置中允许"XXXX公司"访问您的位置信息，然后重新点击签到。';
      showMessage(errorMsg, 'error');
    } else if (error.code === 2) {
      errorMsg = '无法获取您的位置信息，请检查设备的定位功能是否开启';
      showMessage(errorMsg, 'error');
    } else if (error.code === 3) {
      errorMsg = '获取位置超时，请重试';
      showMessage(errorMsg, 'error');
    } else if (error.code === 0 || error.message && error.message.includes('飞书客户端')) {
      errorMsg = '请在飞书客户端中打开此页面';
      showMessage(errorMsg, 'error');
    } else {
      // 显示具体的错误信息（如果有）
      errorMsg = error.message || '获取位置失败，请重试';
      showMessage(errorMsg, 'error');
    }
    return;
  }

  try {
    const response = await $.ajax({
      url: '/checkin',
      method: 'POST',
      contentType: 'application/json',
      dataType: 'json',
      data: JSON.stringify({
        latitude: latitude,
        longitude: longitude
      })
    });

    console.log('========== 收到签到响应 ==========');
    console.log('response:', response);
    console.log('response.success:', response.success);
    console.log('response.message:', response.message);
    console.log('response.seat_num:', response.seat_num);
    console.log('response.banquet_num:', response.banquet_num);
    console.log('response 的所有键:', Object.keys(response));
    console.log('=====================================');

    // ✅ 后端现在返回 HTTP 200，所有业务逻辑都在这里处理
    if (response.success) {
      console.log('✅ 签到成功');
      // 显示签到成功状态
      $btnText.text('已签到');
      $btnIcon.html('<svg viewBox="0 0 24 24"><path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z"/></svg>');

      // 隐藏座位预览卡片（因为已经签到成功了）
      $('#seatPreviewCard').slideUp();

      // 显示完整签到信息
      showCheckinInfo(response);
    } else {
      // 签到失败 - 处理不同类型的业务错误
      $('#statusMessage').removeClass('show').hide();

      if (response.out_of_range) {
        // 不在签到范围内 - 特殊展示
        console.log('❌ 超出签到范围');
        showOutOfRangeMessage(response.message, response.distance);
      } else if (response.need_location) {
        // 需要位置信息
        console.log('❌ 需要位置信息');
        showMessage(response.message, 'error');
      } else if (response.occupied || response.not_exist) {
        // 座位问题
        console.log('❌ 座位问题');
        showMessage(response.message, 'error');
      } else {
        // 其他业务错误
        console.log('❌ 其他错误:', response.message);
        showMessage(response.message, 'info');
      }

      resetButton();
    }
  } catch (error) {
    // ✅ catch 块只处理真正的网络/服务器错误（HTTP 4xx/5xx）
    console.error('❌ 网络/服务器错误:', error);
    console.error('error.status:', error.status);
    console.error('error.statusText:', error.statusText);

    let errorMsg = '网络连接失败，请稍后重试';

    if (error.status === 401) {
      errorMsg = '登录已过期，请刷新页面重新登录';
    } else if (error.status === 500) {
      errorMsg = '服务器错误，请稍后重试或联系工作人员';
    } else if (error.statusText) {
      errorMsg = `网络错误: ${error.statusText}`;
    }

    showMessage(errorMsg, 'error');
    resetButton();
  }
}

function resetButton() {
  const $btn = $('#checkinBtn');
  $btn.prop('disabled', false).removeClass('checking');
  $('#btnText').text('再试一次');
  $('#btnIcon').html('<svg viewBox="0 0 24 24"><path d="M17.65 6.35C16.2 4.9 14.21 4 12 4c-4.42 0-7.99 3.58-7.99 8s3.58 8 8 8-3.58 0-6.4-7.99 3.35L6 8.17l-1.42-1.41L9 19 21 7l-1.41-1.41L9 16.17z"/></svg>');
}

function showMessage(message, type, clickable = false) {
  const $statusMessage = $('#statusMessage');
  $statusMessage
    .removeClass('success error info')
    .removeClass('clickable')
    .off('click');

  if (clickable) {
    $statusMessage.addClass(type + ' show clickable');
    $statusMessage.html(message);
    $statusMessage.on('click', function() {
      window.location.href = '/seats';
    });
  } else {
    $statusMessage.addClass(type + ' show').text(message);
  }
}

function enableCheckinButton() {
  $('#checkinBtn').prop('disabled', false);
  $('#btnText').text('立即签到');
  $('#btnIcon').html('<svg viewBox="0 0 24 24"><path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z"/></svg>');
}

function resetButton() {
  const $btn = $('#checkinBtn');
  $btn.prop('disabled', false).removeClass('checking');
  $('#btnText').text('立即签到');
  $('#btnIcon').html('<svg viewBox="0 0 24 24"><path d="M9 16.17L4.83 12l-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17z"/></svg>');
}

function showCheckinInfo(data) {
  console.log('=== showCheckinInfo 被调用 ===');
  console.log('data:', data);

  // 显示签到时间
  const checkinTime = data.checkin_time || (data.checked_in && data.checkin_time);
  if (checkinTime) {
    $('#checkinTime').text(checkinTime);
  }

  // 显示座位号
  const seatNum = data.seat_num;
  if (seatNum) {
    $('#seatNum').text(seatNum);
    $('#seatRow').show();
  } else {
    $('#seatRow').hide();
  }

  // 显示晚宴桌号
  const banquetNum = data.banquet_num;
  if (banquetNum) {
    $('#banquetNum').text(banquetNum + '桌');
    $('#banquetRow').show();
  } else {
    $('#banquetRow').hide();
  }

  // 显示签到信息区域（包括详细信息）
  $('#checkinInfoContent').show();
  $('#checkinInfo').slideDown();
}

/**
 * 显示已签到状态（只显示跳转按钮，不显示详细信息）
 */
function showCheckedInState() {
  console.log('=== showCheckedInState 被调用 ===');

  // 隐藏所有详细信息
  $('#checkinInfoContent').hide();

  // 只显示签到信息区域（包含跳转按钮）
  $('#checkinInfo').slideDown();
}

/**
 * 显示"不在签到范围内"的特殊提示
 * @param {string} message - 错误消息
 * @param {number} distance - 距离会场的米数
 */
function showOutOfRangeMessage(message, distance) {
  console.log('=== 显示超出范围提示 ===');
  console.log('距离:', distance, '米');

  const $statusMessage = $('#statusMessage');
  const $checkinBtn = $('#checkinBtn');

  // 格式化距离显示
  let distanceDisplay = '';
  let distanceIcon = '';
  let tips = '';

  if (distance >= 1000) {
    const distanceKm = (distance / 1000).toFixed(1);
    distanceDisplay = `${distanceKm} 公里`;

    // 根据距离给出不同的提示
    if (distance > 100000) { // 超过100公里，可能是跨省/跨市
      distanceIcon = '✈️';
      tips = '太远了！您可能还在其他城市，请到年会现场后再签到';
    } else if (distance > 10000) { // 10-100公里
      distanceIcon = '🚗';
      tips = '距离较远，请确认您已到达年会现场';
    } else if (distance > 1000) { // 1-10公里
      distanceIcon = '🚶';
      tips = '还有一段距离，建议步行或打车前往会场';
    }
  } else {
    distanceDisplay = `${Math.round(distance)} 米`;

    if (distance > 500) {
      distanceIcon = '🚶';
      tips = '快到了！再走一小段路就到了';
    } else if (distance > 200) {
      distanceIcon = '📍';
      tips = '很近了！请再靠近一些';
    } else {
      distanceIcon = '🎯';
      tips = '就在附近，请精确定位';
    }
  }

  // 创建带表情符号和强调的HTML内容
  const htmlContent = `
    <div style="display: flex; flex-direction: column; gap: 12px; align-items: center; width: 100%;">
      <!-- 距离显示卡片 -->
      <div style="display: flex; align-items: center; justify-content: center; gap: 10px;
                  background: rgba(0, 0, 0, 0.35);
                  padding: 14px 18px;
                  border-radius: 10px;
                  width: 100%;
                  box-sizing: border-box;
                  border: 2px solid rgba(255, 255, 255, 0.2);
                  box-shadow: inset 0 2px 8px rgba(0,0,0,0.2);">
        <span style="font-size: 28px; filter: drop-shadow(0 2px 4px rgba(0,0,0,0.3));">
          ${distanceIcon}
        </span>
        <div style="flex: 1;">
          <div style="font-size: 22px; font-weight: bold;
                      color: #ffffff;
                      text-align: center;
                      text-shadow: 0 2px 6px rgba(0,0,0,0.4);
                      letter-spacing: 1px;">
            当前距离：${distanceDisplay}
          </div>
          <div style="font-size: 13px;
                      font-weight: 600;
                      color: #ffd700;
                      text-align: center;
                      text-shadow: 0 1px 3px rgba(0,0,0,0.4);
                      margin-top: 4px;">
            ⚠️ 需在 200 米内签到
          </div>
        </div>
      </div>
    </div>
  `;

  // 清除之前的样式和类
  // ✅ 调用 .show() 清除 .hide() 设置的 display: none
  $statusMessage
    .show()  // ← 重要：清除 .hide() 的效果
    .removeClass('success error info clickable warning')
    .off('click')
    .html(htmlContent)
    .css({
      'background': 'linear-gradient(135deg, #ff6b6b 0%, #ee5a24 100%) !important',
      'border': '3px solid #ffd700 !important',
      'box-shadow': '0 6px 25px rgba(238, 90, 36, 0.6) !important',
      'animation': 'shake 0.6s ease-in-out',
      'padding': '18px 22px !important',
      'color': '#ffffff !important',
      'font-size': '15px'
    });

  // 为按钮添加抖动效果提醒用户
  $checkinBtn.addClass('shake-animation');
  setTimeout(() => {
    $checkinBtn.removeClass('shake-animation');
  }, 600);

  // 添加CSS动画（如果还没添加）
  if (!$('style[data-checkin-animations]').length) {
    $('head').append(`
      <style data-checkin-animations>
        @keyframes shake {
          0%, 100% { transform: translateX(0); }
          10%, 30%, 50%, 70%, 90% { transform: translateX(-6px); }
          20%, 40%, 60%, 80% { transform: translateX(6px); }
        }
        .shake-animation {
          animation: shake 0.6s ease-in-out;
        }
      </style>
    `);
  }

  // 6秒后自动淡化提示动画（但仍保留消息）
  setTimeout(() => {
    $statusMessage.css({
      'animation': '',
      'box-shadow': '0 4px 15px rgba(238, 90, 36, 0.4)'
    });
  }, 6000);
}
