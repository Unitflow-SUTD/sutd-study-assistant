"""Console-only language selection; credential values never pass through translation.

The development entry defaults to Chinese. A portable entry selects its release
language before calling the school CLI. Wrappers are local imports, not global patches.
"""
from __future__ import annotations

import builtins
from contextvars import ContextVar


_LANGUAGE = ContextVar("unitflow_school_language", default="zh")

_ENGLISH = {
    "已自动选择 Google Authenticator，正在等待验证码页面。": "Google Authenticator selected automatically. Waiting for the code page.",
    "已尝试选择 Google Authenticator；若网页没有继续，请手动选择，程序不会重复点击。": "Google Authenticator selection was attempted. If the page does not continue, select it manually; the app will not click again.",
    "程序已自动提交验证码，但尚未取得学校接受该验证码的确认；本次只确认登录成功，新绑定暂不启用。": "The app submitted a code, but the school's acceptance has not been confirmed. Only sign-in is confirmed; the new connection remains pending.",
    "学校出现验证方式列表时，程序会自动选择 Google Authenticator，再填写验证码。": "When the school shows its security-method list, the app will select Google Authenticator and then fill in the code.",
    "尚未提供本机绑定密钥，请在网页选择可用的验证方式并手动登录。": "No local authenticator key was provided. Choose an available security method on the school page and sign in manually.",
    "本次登录成功，但未确认自动提交完成，尚未验证程序自动填写 OTP；新绑定暂不启用。": "Sign-in succeeded, but automatic code submission has not been confirmed. Automatic OTP is unverified; the new connection remains pending.",
    "学校已接受程序提交的验证码，但当次自动验证未完成账号确认；后续登录成功，新绑定仍保留待验证。": "The school accepted the app's code, but account confirmation did not finish during that automatic attempt. A later sign-in succeeded; the new connection remains pending.",
    "请在 Edge 完成学校登录或手机确认；程序会自动继续，无需回来按回车。": "Complete school sign-in or phone approval in Edge. The app will continue automatically; you do not need to return and press Enter.",
    "绑定页面出现后会自动读取密钥。需要手动输入时，切回此窗口按 F2；按 Esc 暂停。": "The setup key will be read automatically when its page appears. Return to this window and press F2 for manual entry, or Esc to pause.",
    "已到绑定页面，正在等待学校显示密钥；你可以继续操作网页，或按 F2 手动输入。": "The setup page is open. Waiting for the school to show its key; continue on the page or press F2 for manual entry.",
    "已完成学校登录，正在打开验证器设置。": "School sign-in is complete. Opening authenticator settings.",
    "已打开 Google Authenticator 设置；如学校要求再次验证身份，请在网页或手机完成。": "Google Authenticator setup is open. Complete any further identity check on the school page or your phone.",
    "学校已绑定 Google Authenticator。程序不会重置已有验证器，请使用原绑定密钥或在学校处理重新绑定。": "Google Authenticator is already enrolled at the school. The app will not reset it; use the existing setup key or manage reconnection at the school.",
    "请在 Google Authenticator 这一行点击 Set up；出现绑定页面后程序会自动继续。": "Click Set up in the Google Authenticator row. The app will continue automatically when the setup page appears.",
    "等待已暂停，浏览器和已完成步骤仍保留。可在下面重试读取或手动输入密钥。": "Waiting has paused. Your browser and completed steps are kept. Retry reading the key or enter it manually below.",
    "程序会尽量自动打开绑定页面并导入密钥；手机确认和学校最后的绑定确认由你完成。": "The app will open setup and import the key where supported. Complete phone approval and the school's final enrollment confirmation yourself.",
    "首次连接会打开 Google Authenticator 设置，请保留现有手机 Okta 验证方式。": "The first connection opens Google Authenticator setup. Keep your existing phone Okta method.",
    "正在核对学校登录页面；已在本机输入密码时会尝试自动登录，否则请在网页输入。": "Checking the school sign-in page. Your locally entered password will be used when supported.",
    "已识别 Google Authenticator 验证页面，正在核对账号和学校网址。": "Google Authenticator prompt detected. Checking the account and school address.",
    "这一步需要你在 Edge 中手动完成学校验证。": "Complete this school verification step in Edge.",
    "网页尚未确认当前账号，请在 Edge 中手动完成验证。": "The page has not confirmed the account. Continue verification in Edge.",
    "正在等待 eDimension 确认登录账号。": "Waiting for eDimension to confirm the signed-in account.",
    "正在等待学校页面加载或等待你在 Edge 中操作。": "Waiting for the school page to load or for your action in Edge.",
    "页面跳到了未核实的域名，测试已停止；请勿在该页面输入密码。": "The page moved to an unverified address. Sign-in stopped; do not enter a password there.",
    "测试浏览器已关闭。": "The sign-in browser was closed.",
    "登录成功，学校已确认是你输入的账号。": "Signed in. The school confirmed the expected account.",
    "尚未导入这个账号的长期密钥，请先手动登录。": "No authenticator key is saved for this account. Sign in manually first.",
    "登录尚未完成，可以在当前窗口继续处理或重试。": "Sign-in is incomplete. Continue or retry in this window.",
    "暂时无法连接学校，请检查网络后再试。": "Cannot connect to the school right now. Check your connection and retry.",
    "账号、网址或权限未通过核对，已停止自动验证。": "The account, address or permission check failed. Automatic verification stopped.",
    "这个账号已有登录任务在运行，请等待它结束。": "Another sign-in is running for this account. Wait for it to finish.",
    "本次登录测试已取消。": "This sign-in attempt was cancelled.",
    "本次登录未能完成，可以在当前窗口重试或重新绑定。": "Sign-in did not complete. Retry or reconnect in this window.",
    "缺少浏览器运行组件，请使用工作区中的“真实学校登录测试”入口。": "Browser components are missing. Extract the complete portable ZIP and start it again.",
    "无法打开测试用 Edge。请确认已安装 Edge，并关闭上一次测试窗口后重试。": "Could not open Edge. Check that Microsoft Edge is installed and close the previous test window before retrying.",
    "同一账号的测试浏览器正在使用中，请先结束上一次测试。": "This account's browser is already in use. Finish the other sign-in first.",
    "已取消当前操作，本次测试不会继续。": "Cancelled. This operation will not continue.",
    "当前窗口无法隐藏输入，请使用本机测试窗口输入密码或密钥。": "Hidden input is unavailable here. Use the local application window to enter a password or key.",
    "账号格式不正确，请输入平时登录学校 EASE 使用的账号。": "Invalid account format. Enter the account you normally use for EASE.",
    "学校登录网址未通过核对。": "The school sign-in address could not be verified.",
    "长期密钥格式不正确。它不是手机上的六位验证码，也不是账号密码。": "Invalid setup key format. Use the long-term authenticator key, not a six-digit code or password.",
    "密钥导入内容格式不正确，请检查是否复制了完整的学校绑定信息。": "Invalid setup information. Check that you copied the complete school-provided key or setup URI.",
    "这份绑定信息的验证码参数暂不受支持，请核对完整学校绑定信息后重新输入。": "These authenticator settings are not supported. Check the complete school setup information and retry.",
    "绑定信息中的验证码算法暂不支持，请检查学校提供的完整绑定信息。": "This authenticator algorithm is not supported. Check the complete school setup information.",
    "绑定信息中的验证码位数暂不支持，请检查学校提供的完整绑定信息。": "This code length is not supported. Check the complete school setup information.",
    "绑定信息中的验证码周期暂不支持，请检查学校提供的完整绑定信息。": "This code period is not supported. Check the complete school setup information.",
    "这个账号已经保存过密钥。程序不会覆盖已有绑定。": "This account already has a saved key. The existing connection has been kept.",
    "这个账号还没有保存长期密钥。": "No authenticator key is saved for this account yet.",
    "本地数据目录存在异常链接，已停止访问。": "An unsafe link was found in the local data folder. Access stopped.",
    "当前环境不支持 Windows 用户加密保护。": "Windows user encryption is unavailable in this environment.",
    "无法访问本地加密数据，请检查文件夹是否可用。": "Cannot access local encrypted data. Check that the application folder is accessible.",
    "无法使用当前 Windows 用户解密或保护密钥。": "The current Windows user could not protect or decrypt the key.",
    "本地加密记录无法读取，程序未继续自动验证。": "The encrypted record could not be read. Automatic verification stopped.",
    "这个账号已有连接任务在运行，请先完成或关闭另一个测试窗口。": "Another connection task is running for this account. Finish or close that test window first.",
    "待验证的绑定已变化，请重新验证当前绑定。已有正式绑定保留。": "The pending connection changed. Verify it again; the active connection was kept.",
    "学校返回的账号与当前账号不一致，已停止自动操作。": "The school returned a different account. Automatic actions stopped.",
    "请只输入学校绑定时的长期密钥；不要输入账号密码、恢复码或六位验证码。": "Enter only the school's authenticator setup key, not a password, recovery code or six-digit code.",
    "首次使用这个账号，接下来会引导你完成一次绑定。": "This account is new to Unitflow. Let's connect its authenticator.",
    "密码仅用于本次操作。重试时会复用本次输入，退出后不保存。": "Your password is used only for this operation and its retries. It is not saved when you exit.",
    "学校登录密码（隐藏输入；直接回车可在网页手动输入或复用登录状态）：": "School password (hidden; Enter to use the browser or an existing session): ",
    "回车重试；r 重新绑定；p 重新输入密码；0 保存进度并退出：": "Enter to retry; r reconnect; p change password; 0 save progress and exit: ",
    "选项不正确，请输入菜单中列出的选项，不需要重新启动。": "Choose one of the listed options. You do not need to restart.",
    "请选择学校账号：": "Choose a school account:",
    "输入账号序号，或 n 添加账号，0 退出：": "Enter an account number; n add an account; 0 exit: ",
    "有一份尚未完成自动验证的绑定，可以继续上次的步骤。": "A connection is waiting for automatic verification. You can continue where you left off.",
    "已保存这个账号的连接信息，日常使用会复用学校登录状态。": "This account has a saved connection. Regular sign-in reuses its school session.",
    "回车登录；r 重新绑定；a 换账号；0 退出：": "Enter to sign in; r reconnect; a change account; 0 exit: ",
    "学校没有接受本次验证码。可能与验证码时效、电脑时间或绑定信息有关；可以重试或重新绑定。": "The school did not accept this code. Check code expiry, computer time or the connection; then retry or reconnect.",
    "Unitflow — 真实学校登录测试": "Unitflow - School Connection Test",
    "本次只测试 SUTD eDimension 和 EASE 登录，不扫描课程、不下载文件。": "This test signs in to SUTD eDimension and EASE. It does not scan courses or download files.",
    "首次绑定，之后直接使用；连接需要恢复时可在这里重新绑定。": "Connect once, then sign in normally. Return here to reconnect if needed.",
    "学校 OTP 长期密钥或绑定 URI（输入不会显示；直接回车返回菜单）：": "School authenticator key or setup URI (hidden; Enter to return): ",
    "长期密钥已使用当前 Windows 用户加密保存，输入内容没有显示在窗口中。": "The key was encrypted for the current Windows user. Your input was not displayed.",
    "这个学校账号已经保存过加密密钥。保存密钥不代表学校已确认绑定完成。": "An encrypted key is saved for this account. Saving a key alone does not confirm school enrollment.",
    "1. 直接测试自动 OTP（直接回车也选此项）": "1. Test automatic OTP (Enter also selects this)",
    "3. 继续上次未完成的首次绑定，使用已保存的同一份密钥": "3. Continue unfinished enrollment using the same saved key",
    "2. 先打开学校网页手动登录": "2. Open the school page for manual sign-in",
    "0. 退出": "0. Exit",
    "继续绑定只适用于学校仍使用上次那份密钥的情况。如果学校重新生成了二维码或密钥，不能自动复用旧密钥。": "Resume only if the school still uses the same setup key. A new school QR code or key requires a new connection.",
    "请选择 1、3、2 或 0：": "Choose 1, 3, 2 or 0: ",
    "这个学校账号还没有保存 OTP 长期密钥。": "No authenticator setup key is saved for this school account.",
    "长期密钥是绑定验证器时学校提供的一串字母和数字，不是手机上不断变化的六位验证码。": "The setup key is the letters and digits supplied during enrollment, not the changing six-digit code.",
    "Unitflow 可以作为 OTP 验证器，不需要安装 Google Authenticator 手机应用。": "Unitflow can act as the authenticator. You do not need the Google Authenticator phone app.",
    "如果还没绑定，请选 3，由你在学校网页完成一次首次绑定；学校页面把这种方式叫 Google Authenticator。": "For first-time enrollment choose 3. The school calls this method Google Authenticator.",
    "1. 我已有学校绑定的长期密钥，在本机隐藏输入后测试自动验证码": "1. I have the school's setup key; import it with hidden input and test automatic codes",
    "2. 我没有长期密钥，先打开学校网页手动登录": "2. I do not have a setup key; sign in manually first",
    "3. 我还未绑定：让 Unitflow 作为验证器，先完成首次绑定": "3. Connect Unitflow as my authenticator for the first time",
    "请保留手机现有的 Okta 验证方式。学校绑定的填写、确认和提交均由你本人完成，程序不会自动修改验证方式。": "Keep your existing phone Okta method. You complete the school's enrollment confirmations yourself.",
    "请选择 1、2、3 或 0（直接回车也会退出）：": "Choose 1, 2, 3 or 0 (Enter also exits): ",
    "本次手动完成学校验证码验证；若已提供密码，程序仍可自动填写学校登录密码。": "Complete verification manually this time. An already provided password can still be filled automatically.",
    "本次已确认：程序自动提交了 OTP 验证码，并通过了学校账号确认。": "Verified: the school accepted the automatic code and confirmed the expected account.",
    "本次只确认登录成功，尚未验证程序自动填写 OTP；可能是手动验证或已有登录状态。": "Signed in, but automatic OTP was not verified. A manual verification or existing session may have been used.",
    "暂时无法连接学校，已有绑定已保留。网络恢复后可直接重试。": "Cannot reach the school right now. Your connection was kept; retry when the network is available.",
    "登录测试已取消。": "Sign-in cancelled.",
    "暂时无法完成这次登录测试，已保存的连接信息仍保留。": "Sign-in could not complete. Your saved connection information was kept.",
    "自动验证码最多提交一次；手机推送、图形验证码等步骤仍需要你手动完成。": "One automatic code is submitted per attempt. Complete phone approval, CAPTCHA or other required steps yourself.",
    "如果学校让你选择验证方式，请选择 Google Authenticator。": "If the school asks you to choose a method, select Google Authenticator.",
    "学校 EASE 登录账号（通常为学号；直接回车或输入 0 退出）：": "School EASE account (usually your student ID; Enter or 0 to exit): ",
    "账号格式不正确，请重新输入平时登录学校 EASE 使用的账号，不需要重新启动。": "Invalid account format. Enter your usual EASE account again; no restart is needed.",
    "登录成功，但尚未确认新绑定可以自动验证。待验证的密钥和原有绑定都已保留。": "Signed in, but the new connection's automatic verification is not confirmed. Both pending and active keys were kept.",
    "已有绑定和待完成的绑定都会保留；一次登录失败不会自动清除绑定。": "Active and pending connections are kept. One failed sign-in does not erase them.",
    "暂时无法完成这次操作，已保存的连接信息仍保留。": "This operation could not complete. Your saved connection information was kept.",
    "本次输入没有保存，也没有向学校提交验证；可以在当前步骤重新输入。": "This input was not saved or submitted to the school. You can correct it here.",
    "1. 重新输入（回车）  2. 返回上一级菜单  0. 取消本次测试：": "1. Try again (Enter)  2. Back  0. Cancel this attempt: ",
    "程序会用你本次在本机隐藏输入的密码登录学校，密码不会保存。": "Using the password you entered locally for this operation. It will not be saved.",
    "为了确认本次登录流程确实运行，本次使用全新测试会话，仍需完成学校密码验证。": "A fresh browser session will verify this connection. Complete any school password check it requires.",
    "之前保存的浏览器登录状态会保留，不会复制到本次测试窗口。": "Your existing browser session is kept and is not copied into this verification session.",
    "绑定完成，已验证学校接受自动验证码。以后直接登录即可，需要时可选择重新绑定。": "Connected. The school accepted the automatic code. Sign in normally next time, or reconnect when needed.",
    "登录成功，可以继续常态使用。": "Signed in successfully. Your connection is ready to use.",
    "绑定信息格式不正确，请重新检查学校提供的完整信息。": "Invalid setup information. Check the complete information supplied by the school.",
    "本次没有提供密码，请在 Edge 的学校网页中手动输入。": "No password was provided. Enter it on the school page in Edge if requested.",
    "先检查已保存的登录状态；只有学校要求密码时才提示输入。": "Checking the saved session first. You will only be asked for a password if the school requires it.",
    "自动验证尚未完成，请在 Edge 中手动继续。程序不会重复发送验证码。": "Automatic verification is incomplete. Continue in Edge; the code will not be sent again automatically.",
    "请在学校网页中手动输入密码。": "Enter your password on the school page.",
    "这一步无法自动填写密码，请在学校网页手动继续；程序不会重复提交密码。": "The password cannot be filled at this step. Continue on the school page; it will not be submitted again automatically.",
    "已在核实的学校登录页面提交账号密码，正在等待学校验证。": "Account and password submitted to the verified school page. Waiting for verification.",
    "当前页面未自动提交账号密码，请在学校页面手动继续。程序不会重复尝试密码。": "Account and password were not submitted on this page. Continue at the school; the password will not be retried automatically.",
    "Unitflow 可以直接作为学校的 TOTP 验证器，无需安装 Google 手机应用。": "Unitflow can be your school authenticator. No Google phone app is required.",
    "第 1 步：在学校连接验证器。程序会打开安全设置并定位 Google Authenticator。": "Step 1: connect an authenticator at the school. Opening security settings and locating Google Authenticator.",
    "保留现有手机 Okta。开始新增验证器、手机确认及学校最后的绑定确认由你本人完成。": "Keep your phone's Okta method. Start setup, approve any phone request and confirm enrollment yourself.",
    "现在可以粘贴学校长期密钥（输入隐藏；完成后回车，留空返回菜单）：": "Paste the school setup key here (hidden; Enter when done, or leave blank to return): ",
    "请选择导入方式。这里是菜单，请勿粘贴密钥。": "Choose an import method. This is a menu; do not paste a key here.",
    "回车或 1：从当前学校网页自动读取密钥。": "Enter or 1: read the setup key from the current school page.",
    "2：手动输入密钥（先输入 2 并回车，下一步才会隐藏输入密钥）。": "2: enter a key manually (type 2 and press Enter first; the next prompt hides your key).",
    "3：返回学校安全设置；0：暂停并退出。": "3: open school security settings; 0: pause and exit.",
    "请输入操作编号 1、2、3、0，或直接回车自动读取：": "Choose 1, 2, 3 or 0; Enter reads the key automatically: ",
    "绑定密钥已在本机加密保存，没有显示在控制台或测试记录中。": "The setup key was encrypted on this PC. It was not shown in the console or saved in test reports.",
    "请在学校页面手动填入并确认。若已过期，选 1 获取新的验证码。": "Enter this code on the school page and confirm. If it expires, choose 1 for a fresh code.",
    "正在重新绑定。新密钥会先单独保存，实际自动登录验证通过后才在本机启用。": "Reconnecting. The new key will be kept separately until automatic sign-in is verified.",
    "若学校仍显示旧的 Google Authenticator，请按学校设置流程由你本人处理；保留手机 Okta。": "If an old Google Authenticator is still listed, manage it through the school's settings yourself. Keep your phone's Okta method.",
    "将继续上次尚未完成的同一轮绑定，使用本机已保存的密钥。": "Resuming the same unfinished enrollment with the key saved on this PC.",
    "请勿重新生成或重置学校密钥。若学校已经换了密钥，请取消；本工具不会覆盖已有记录。": "Do not generate another key while resuming. If the school key changed, cancel and start a new connection instead.",
    "接下来由你在学校页面添加 Google Authenticator，并完成学校要求的身份确认。": "Add Google Authenticator on the school page and complete the identity checks it requests.",
    "学校登录账号密码已自动提交。若学校要求手机确认，请在手机上完成。": "Account and password submitted. Complete any school phone approval on your phone.",
    "请在学校页面点击 Google Authenticator 的 Set up，并完成要求的身份确认。": "Click Set up beside Google Authenticator at the school and complete the required identity check.",
    "这里只接受操作编号，不接收密钥。若要手动输入密钥，请先输入 2 并回车。": "This menu accepts only an option number. To enter a key, type 2 and press Enter first.",
    "学校网页已切换到验证码确认页；请用下面的本机验证码手动完成学校确认。": "The school page is ready for a confirmation code. Enter the code shown below and confirm there.",
    "请在学校页面点击“下一步”，再用本机验证码完成确认。": "Click Next on the school page, then confirm with the code shown here.",
    "这次输入的格式无法识别，请在当前步骤重新输入。浏览器和已完成步骤都会保留。": "That format was not recognized. Try again here; the browser and completed steps will stay open.",
    "当前没有读到学校绑定密钥。请先查看 Edge 是否停在 Google Authenticator 的绑定二维码或密钥页面。": "The school setup key could not be read. Check that Edge is showing the Google Authenticator setup QR code or key page.",
    "若学校还要求手机确认，请完成手机确认后重试；若已看到长期密钥，请输入 2 并回车，进入隐藏输入。": "Complete any phone check and retry. If you can already see the setup key, type 2 and press Enter to open hidden key input.",
    "手动导入完成。接下来输入 1 显示六位验证码，再填入学校页面确认。": "Manual import is complete. Next, choose 1 to display the six-digit code and enter it on the school page.",
    "回车继续：": "Press Enter to continue: ",
    "已自动定位到 Google Authenticator。请点击这一行的 Set up，并完成学校要求的身份确认。": "Google Authenticator is in view. Click its Set up button and complete the school's identity check.",
    "请在 Edge 回到上次尚未完成的 Google Authenticator 绑定步骤。": "Return to the unfinished Google Authenticator setup step in Edge.",
    "1. 继续用本机已保存的密钥显示绑定验证码": "1. Show a confirmation code from the saved key",
    "第 2 步：在学校出现绑定二维码后，回到这里按回车，自动读取并在本机加密保存。": "Step 2: when the school shows its setup QR code, return here and press Enter to import and encrypt the key.",
    "请使用未分享的绑定信息；二维码和密钥不要截图或发到聊天中。": "Use setup information you have not shared. Keep its QR code and key out of screenshots and chat.",
    "本机已有这个账号的密钥，将使用已有记录，不会覆盖。": "Using this account's existing saved key.",
    "第 3 步：在学校输入六位码并确认，完成后按回车验证连接。": "Step 3: enter the six-digit code and confirm at the school. Then press Enter here to verify the connection.",
    "其他操作：1 刷新六位码；0 保存进度，下次继续。": "Other options: 1 refresh the code; 0 save progress and continue later.",
    "选项无效，请重新输入，浏览器会保持打开。": "Invalid option. Try again; the browser will stay open.",
    "本机密钥已保留；学校绑定是否完成尚未验证。": "The key was kept on this PC. School enrollment has not been verified yet.",
    "请输入 1、2 或 0。": "Enter 1, 2 or 0.",
    "已在学校确认后，回车继续：": "After confirming at the school, press Enter to continue: ",
    "按回车继续上次绑定并显示验证码；输入 0 暂停：": "Enter to resume setup and show a code; 0 to pause: ",
}

_ENGLISH["已尝试打开绑定页面，正在等待跳转。若页面没有变化，请手动继续，程序不会重复点击。"] = (
    "Setup was attempted. Waiting for the next page. If nothing changes, continue manually; it will not be clicked again."
)

_FORMATS = {
    "school_account": ("学校账号：{account}", "School account: {account}"),
    "binding_code": ("绑定用验证码：{code}（约 {seconds} 秒内有效）",
                     "Confirmation code: {code} (valid for about {seconds} seconds)"),
    "pending_actions": ("回车继续绑定；r 开始新绑定；a 换账号；0 退出：",
                        "Enter to continue setup; r start a new connection; a change account; 0 exit: "),
    "pending_with_active_actions": (
        "回车继续绑定；r 开始新绑定；a 换账号；0 退出；l 使用原有绑定登录：",
        "Enter to continue setup; r start a new connection; a change account; 0 exit; l use the active connection: "),
}


def set_language(language: str) -> None:
    if language not in {"zh", "en"}:
        raise ValueError("Unsupported console language")
    _LANGUAGE.set(language)


def text(value: str) -> str:
    """Translate a fixed UI message, never an input value or an account label."""
    return _ENGLISH.get(value, value) if _LANGUAGE.get() == "en" else value


def message(name: str, **values) -> str:
    """Select the template first, then insert values without translating them."""
    template = _FORMATS[name][int(_LANGUAGE.get() == "en")]
    return template.format(**values)


def print_message(*values, **kwargs):
    builtins.print(*(text(value) if isinstance(value, str) else value for value in values), **kwargs)


def input_message(prompt=""):
    return builtins.input(text(prompt))
