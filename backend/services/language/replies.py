"""Every sentence the agent can say. Fixed text, so it can never invent a promise."""
from datetime import date

LANGS = ("en", "hinglish", "hi", "ta")

T = {
 "open_CUSTOMER_NOT_REACHABLE": {
  "en": "{hello} this is Dellivery about your {brand} order ({item}). We tried to deliver it but could not reach you. Which day and time should we come again: morning, afternoon or evening?",
  "hinglish": "{hello} Dellivery se, aapke {brand} order ({item}) ke baare mein. Hum delivery ke liye aaye the par aapse baat nahi ho payi. Dobara kis din aur kab aayein: subah, dopahar ya shaam?",
  "hi": "{hello} Dellivery से, आपके {brand} ऑर्डर ({item}) के बारे में। हम डिलीवरी के लिए आए थे, पर आपसे संपर्क नहीं हो पाया। दोबारा किस दिन और कब आएँ: सुबह, दोपहर या शाम?",
  "ta": "{hello} உங்கள் {brand} ஆர்டர் ({item}) பற்றி Dellivery-இலிருந்து. டெலிவரிக்கு வந்தோம், ஆனால் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எந்த நாள், எப்போது வரலாம்: காலை, மதியம் அல்லது மாலை?"},
 "open_FUTURE_DELIVERY_REQUESTED": {
  "en": "{hello} this is Dellivery about your {brand} order ({item}). You asked us to deliver it later. Which day and time suits you: morning, afternoon or evening?",
  "hinglish": "{hello} Dellivery se, aapke {brand} order ({item}) ke baare mein. Aapne baad mein delivery ke liye kaha tha. Kaunsa din aur time theek rahega: subah, dopahar ya shaam?",
  "hi": "{hello} Dellivery से, आपके {brand} ऑर्डर ({item}) के बारे में। आपने बाद में डिलीवरी के लिए कहा था। कौन सा दिन और समय ठीक रहेगा: सुबह, दोपहर या शाम?",
  "ta": "{hello} உங்கள் {brand} ஆர்டர் ({item}) பற்றி Dellivery-இலிருந்து. பிறகு டெலிவரி செய்யச் சொன்னீர்கள். எந்த நாள், எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?"},
 "open_ADDRESS_ISSUE": {
  "en": "{hello} this is Dellivery about your {brand} order ({item}). We could not find your address. Please send your house number and street, a landmark, and the 6-digit pincode.",
  "hinglish": "{hello} Dellivery se, aapke {brand} order ({item}) ke baare mein. Humein aapka address nahi mila. Please ghar number aur gali, ek landmark, aur 6 digit ka pincode bhejiye.",
  "hi": "{hello} Dellivery से, आपके {brand} ऑर्डर ({item}) के बारे में। हमें आपका पता नहीं मिला। कृपया घर नंबर और गली, एक लैंडमार्क और 6 अंकों का पिनकोड भेजिए।",
  "ta": "{hello} உங்கள் {brand} ஆர்டர் ({item}) பற்றி Dellivery-இலிருந்து. உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண் மற்றும் தெரு, ஒரு அடையாள இடம், 6 இலக்க பின்கோடு அனுப்புங்கள்."},
 "open_COD_NOT_READY": {
  "en": "{hello} this is Dellivery about your {brand} order ({item}, ₹{amount}). The cash was not ready when we came. Would you like to pay online instead? If you prefer cash, tell us which day and time to come again.",
  "hinglish": "{hello} Dellivery se, aapke {brand} order ({item}, ₹{amount}) ke baare mein. Jab hum aaye tab cash ready nahi tha. Kya aap online pay karna chahenge? Cash hi dena ho to bataiye kis din aur kab aayein.",
  "hi": "{hello} Dellivery से, आपके {brand} ऑर्डर ({item}, ₹{amount}) के बारे में। जब हम आए तब नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे? नकद ही देना हो तो बताइए किस दिन और कब आएँ।",
  "ta": "{hello} உங்கள் {brand} ஆர்டர் ({item}, ₹{amount}) பற்றி Dellivery-இலிருந்து. நாங்கள் வந்தபோது பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா? பணமாகவே தருவதென்றால், எந்த நாள், எப்போது வரலாம் என்று சொல்லுங்கள்."},
 "open_CUSTOMER_REFUSED": {
  "en": "{hello} this is Dellivery about your {brand} order ({item}). It was marked as not accepted. Should we deliver it again, or return it to the seller?",
  "hinglish": "{hello} Dellivery se, aapke {brand} order ({item}) ke baare mein. Ye parcel liya nahi gaya tha. Dobara deliver karein, ya seller ko wapas bhej dein?",
  "hi": "{hello} Dellivery से, आपके {brand} ऑर्डर ({item}) के बारे में। यह पार्सल लिया नहीं गया था। दोबारा डिलीवर करें, या विक्रेता को वापस भेज दें?",
  "ta": "{hello} உங்கள் {brand} ஆர்டர் ({item}) பற்றி Dellivery-இலிருந்து. இந்தப் பார்சல் பெறப்படவில்லை என்று பதிவாகியுள்ளது. மீண்டும் டெலிவரி செய்யலாமா, அல்லது விற்பனையாளருக்குத் திருப்பி அனுப்பலாமா?"},
 "stop_hint": {
  "en": "Reply STOP to stop these messages.", "hinglish": "Message band karne ke liye STOP likhein.",
  "hi": "मैसेज बंद करने के लिए STOP लिखें।", "ta": "செய்திகளை நிறுத்த STOP என்று அனுப்புங்கள்."},
 "ask_when": {
  "en": "Which day should we deliver, and when: morning, afternoon or evening?",
  "hinglish": "Kis din deliver karein, aur kab: subah, dopahar ya shaam?",
  "hi": "किस दिन डिलीवर करें, और कब: सुबह, दोपहर या शाम?",
  "ta": "எந்த நாள் டெலிவரி செய்யலாம், எப்போது: காலை, மதியம் அல்லது மாலை?"},
 "ask_slot": {
  "en": "What time on {day}: morning, afternoon or evening?", "hinglish": "{day} ko kab aayein: subah, dopahar ya shaam?",
  "hi": "{day} को कब आएँ: सुबह, दोपहर या शाम?", "ta": "{day} எப்போது வரலாம்: காலை, மதியம் அல்லது மாலை?"},
 "ask_day": {
  "en": "Which day in the {slot} should we come?", "hinglish": "{slot} ko kis din aayein?",
  "hi": "{slot} को किस दिन आएँ?", "ta": "எந்த நாள் {slot} வரலாம்?"},
 "note_sunday": {
  "en": "We do not deliver on Sundays.", "hinglish": "Sunday ko delivery nahi hoti.",
  "hi": "रविवार को डिलीवरी नहीं होती।", "ta": "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை."},
 "note_far": {
  "en": "We can only book up to 3 days ahead.", "hinglish": "Hum sirf 3 din aage tak book kar sakte hain.",
  "hi": "हम सिर्फ़ 3 दिन आगे तक बुक कर सकते हैं।", "ta": "3 நாட்கள் வரை மட்டுமே பதிவு செய்ய முடியும்."},
 "note_past": {
  "en": "That time is already over for today.", "hinglish": "Aaj ka wo time nikal chuka hai.",
  "hi": "आज का वह समय निकल चुका है।", "ta": "இன்று அந்த நேரம் முடிந்துவிட்டது."},
 "ask_address": {
  "en": "Please send your house number and street, a landmark, and the 6-digit pincode.",
  "hinglish": "Please ghar number aur gali, ek landmark, aur 6 digit ka pincode bhejiye.",
  "hi": "कृपया घर नंबर और गली, एक लैंडमार्क और 6 अंकों का पिनकोड भेजिए।",
  "ta": "வீட்டு எண் மற்றும் தெரு, ஒரு அடையாள இடம், 6 இலக்க பின்கோடு அனுப்புங்கள்."},
 "ask_city": {
  "en": "Which city is this address in?", "hinglish": "Ye address kis sheher mein hai?",
  "hi": "यह पता किस शहर में है?", "ta": "இந்த முகவரி எந்த ஊரில் உள்ளது?"},
 "ask_pincode": {
  "en": "What is the 6-digit pincode?", "hinglish": "6 digit ka pincode kya hai?",
  "hi": "6 अंकों का पिनकोड क्या है?", "ta": "6 இலக்க பின்கோடு என்ன?"},
 "bad_pincode": {
  "en": "{pin} is not a valid pincode. Please send the correct 6-digit pincode.",
  "hinglish": "{pin} sahi pincode nahi hai. Please 6 digit ka sahi pincode bhejiye.",
  "hi": "{pin} सही पिनकोड नहीं है। कृपया 6 अंकों का सही पिनकोड भेजिए।",
  "ta": "{pin} சரியான பின்கோடு அல்ல. சரியான 6 இலக்க பின்கோடை அனுப்புங்கள்."},
 "unserved_pincode": {
  "en": "We do not deliver to pincode {pin}. Please check it, or send another address.",
  "hinglish": "Pincode {pin} par hamari delivery nahi hai. Please check karein, ya doosra address bhejein.",
  "hi": "पिनकोड {pin} पर हमारी डिलीवरी नहीं है। कृपया जाँच लें, या दूसरा पता भेजें।",
  "ta": "பின்கோடு {pin}-க்கு எங்கள் டெலிவரி இல்லை. சரிபார்க்கவும், அல்லது வேறு முகவரி அனுப்புங்கள்."},
 "confirm": {
  "en": "Please check: {plan}. Is this correct?", "hinglish": "Ek baar check karein: {plan}. Kya ye sahi hai?",
  "hi": "एक बार जाँच लें: {plan}। क्या यह सही है?", "ta": "சரிபார்க்கவும்: {plan}. இது சரியா?"},
 "plan_address": {
  "en": "new address {address}", "hinglish": "naya address {address}", "hi": "नया पता {address}", "ta": "புதிய முகவரி {address}"},
 "plan_prepaid": {
  "en": "switch from cash to online payment of ₹{amount}", "hinglish": "cash ki jagah ₹{amount} ka online payment",
  "hi": "नकद की जगह ₹{amount} का ऑनलाइन भुगतान", "ta": "பணத்திற்குப் பதிலாக ₹{amount} ஆன்லைன் கட்டணம்"},
 "plan_slot": {
  "en": "delivery on {day}, {slot}", "hinglish": "delivery {day}, {slot}", "hi": "डिलीवरी {day}, {slot}", "ta": "டெலிவரி {day}, {slot}"},
 "noted": {
  "en": "Noted: {plan}.", "hinglish": "Note kar liya: {plan}.", "hi": "नोट कर लिया: {plan}।", "ta": "குறித்துக்கொண்டேன்: {plan}."},
 "take_time": {
  "en": "No problem. This is not saved yet. Reply yes if it is correct, or tell me what to change.",
  "hinglish": "Koi baat nahi. Ye abhi save nahi hua hai. Sahi ho to haan likhein, ya bataiye kya badalna hai.",
  "hi": "कोई बात नहीं। यह अभी सेव नहीं हुआ है। सही हो तो हाँ लिखें, या बताएँ क्या बदलना है।",
  "ta": "பரவாயில்லை. இது இன்னும் சேமிக்கப்படவில்லை. சரியாக இருந்தால் ஆம் என்று அனுப்புங்கள், அல்லது எதை மாற்ற வேண்டும் என்று சொல்லுங்கள்."},
 "what_change": {
  "en": "No problem. What should I change?", "hinglish": "Koi baat nahi. Kya badalna hai?",
  "hi": "कोई बात नहीं। क्या बदलना है?", "ta": "பரவாயில்லை. எதை மாற்ற வேண்டும்?"},
 "done_address": {
  "en": "Your address is updated.", "hinglish": "Aapka address update ho gaya hai.",
  "hi": "आपका पता अपडेट हो गया है।", "ta": "உங்கள் முகவரி புதுப்பிக்கப்பட்டது."},
 "done_prepaid": {
  "en": "Your order is switched to online payment. Pay here: {link}",
  "hinglish": "Aapka order online payment par switch ho gaya hai. Yahan pay karein: {link}",
  "hi": "आपका ऑर्डर ऑनलाइन भुगतान पर बदल दिया गया है। यहाँ भुगतान करें: {link}",
  "ta": "உங்கள் ஆர்டர் ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. இங்கே செலுத்துங்கள்: {link}"},
 "done_slot": {
  "en": "Done. Your delivery is booked for {day}, {slot}.", "hinglish": "Ho gaya. Aapki delivery {day}, {slot} ke liye book hai.",
  "hi": "हो गया। आपकी डिलीवरी {day}, {slot} के लिए बुक है।", "ta": "முடிந்தது. உங்கள் டெலிவரி {day}, {slot} பதிவு செய்யப்பட்டது."},
 "already_booked": {
  "en": "Your delivery is booked for {day}, {slot}. To change it, tell me the new day and time.",
  "hinglish": "Aapki delivery {day}, {slot} ke liye book hai. Badalna ho to naya din aur time batayein.",
  "hi": "आपकी डिलीवरी {day}, {slot} के लिए बुक है। बदलना हो तो नया दिन और समय बताएँ।",
  "ta": "உங்கள் டெலிவரி {day}, {slot} பதிவு செய்யப்பட்டுள்ளது. மாற்ற வேண்டுமானால் புதிய நாளையும் நேரத்தையும் சொல்லுங்கள்."},
 "confirm_rto": {
  "en": "Okay. Should we cancel the delivery and return this order to the seller?",
  "hinglish": "Theek hai. Kya hum delivery cancel karke order seller ko wapas bhej dein?",
  "hi": "ठीक है। क्या हम डिलीवरी रद्द करके ऑर्डर विक्रेता को वापस भेज दें?",
  "ta": "சரி. டெலிவரியை ரத்து செய்து ஆர்டரை விற்பனையாளருக்குத் திருப்பி அனுப்பலாமா?"},
 "done_rto": {
  "en": "Done. The order will go back to the seller. You do not need to do anything.",
  "hinglish": "Ho gaya. Order seller ko wapas jayega. Aapko kuch nahi karna hai.",
  "hi": "हो गया। ऑर्डर विक्रेता को वापस जाएगा। आपको कुछ नहीं करना है।",
  "ta": "முடிந்தது. ஆர்டர் விற்பனையாளருக்குத் திரும்பும். நீங்கள் எதுவும் செய்ய வேண்டியதில்லை."},
 "no_promise": {
  "en": "Sorry, I cannot offer discounts or refunds. I can deliver the order again, or return it to the seller.",
  "hinglish": "Sorry, main discount ya refund nahi de sakta. Main order dobara deliver karwa sakta hoon, ya seller ko wapas bhej sakta hoon.",
  "hi": "माफ़ कीजिए, मैं छूट या रिफ़ंड नहीं दे सकता। मैं ऑर्डर दोबारा डिलीवर करवा सकता हूँ, या विक्रेता को वापस भेज सकता हूँ।",
  "ta": "மன்னிக்கவும், தள்ளுபடி அல்லது பணத்தைத் திரும்பத் தர என்னால் முடியாது. ஆர்டரை மீண்டும் டெலிவரி செய்யலாம், அல்லது விற்பனையாளருக்குத் திருப்பி அனுப்பலாம்."},
 "redeliver_or_return": {
  "en": "Which would you like?", "hinglish": "Aap kya chahenge?", "hi": "आप क्या चाहेंगे?", "ta": "உங்களுக்கு எது வேண்டும்?"},
 "ask_choice": {
  "en": "Should we deliver the order again, or return it to the seller?", "hinglish": "Order dobara deliver karein, ya seller ko wapas bhej dein?",
  "hi": "ऑर्डर दोबारा डिलीवर करें, या विक्रेता को वापस भेज दें?", "ta": "ஆர்டரை மீண்டும் டெலிவரி செய்யலாமா, அல்லது விற்பனையாளருக்குத் திருப்பி அனுப்பலாமா?"},
 "ask_prepaid": {
  "en": "Would you like to pay online, or pay cash when we come again?", "hinglish": "Aap online pay karenge, ya dobara aane par cash denge?",
  "hi": "आप ऑनलाइन भुगतान करेंगे, या दोबारा आने पर नकद देंगे?", "ta": "ஆன்லைனில் செலுத்துகிறீர்களா, அல்லது மீண்டும் வரும்போது பணமாகத் தருகிறீர்களா?"},
 "close": {
  "en": "Sorry for the trouble. I will not take more of your time. If you need help with this order, reply here and our support team will assist you.",
  "hinglish": "Pareshani ke liye maaf kijiye. Main aapka aur time nahi lunga. Is order mein madad chahiye ho to yahin reply karein, hamari support team madad karegi.",
  "hi": "परेशानी के लिए माफ़ कीजिए। मैं आपका और समय नहीं लूँगा। इस ऑर्डर में मदद चाहिए हो तो यहीं जवाब दें, हमारी सपोर्ट टीम मदद करेगी।",
  "ta": "சிரமத்திற்கு மன்னிக்கவும். உங்கள் நேரத்தை மேலும் எடுக்க மாட்டேன். இந்த ஆர்டரில் உதவி தேவைப்பட்டால் இங்கே பதில் அனுப்புங்கள், எங்கள் உதவிக் குழு உதவும்."},
 "opted_out": {
  "en": "You are opted out. We will not message you again.", "hinglish": "Aapko opt-out kar diya gaya hai. Ab hum aapko message nahi karenge.",
  "hi": "आपके लिए मैसेज बंद कर दिए गए हैं। अब हम आपको मैसेज नहीं करेंगे।", "ta": "உங்களுக்கான செய்திகள் நிறுத்தப்பட்டன. இனி செய்தி அனுப்ப மாட்டோம்."},
 "redirect": {
  "en": "I can only help with the delivery of your {brand} order.", "hinglish": "Main sirf aapke {brand} order ki delivery mein madad kar sakta hoon.",
  "hi": "मैं सिर्फ़ आपके {brand} ऑर्डर की डिलीवरी में मदद कर सकता हूँ।", "ta": "உங்கள் {brand} ஆர்டரின் டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்."},
 "info": {
  "en": "This is Dellivery, the courier for your {brand} order: {item}, ₹{amount}.",
  "hinglish": "Main Dellivery se hoon, aapke {brand} order ka courier: {item}, ₹{amount}.",
  "hi": "मैं Dellivery से हूँ, आपके {brand} ऑर्डर का कूरियर: {item}, ₹{amount}।",
  "ta": "இது Dellivery, உங்கள் {brand} ஆர்டரின் கூரியர்: {item}, ₹{amount}."},
 "care": {
  "en": "I am sorry you are going through this. You do not have to face it alone. Please call Tele-MANAS on 14416 now. It is free and open 24 hours. If you are in immediate danger, call 112. I am also passing this chat to a person in our team.",
  "hinglish": "Mujhe afsos hai ki aap itni takleef mein hain. Aap akele nahi hain. Please abhi Tele-MANAS ko 14416 par call karein. Ye free hai aur 24 ghante khula hai. Turant khatra ho to 112 par call karein. Main ye chat hamari team ke ek vyakti ko bhi de raha hoon.",
  "hi": "मुझे अफ़सोस है कि आप इतनी तकलीफ़ में हैं। आप अकेले नहीं हैं। कृपया अभी टेली-मानस को 14416 पर कॉल करें। यह मुफ़्त है और 24 घंटे खुला है। तुरंत ख़तरा हो तो 112 पर कॉल करें। मैं यह चैट हमारी टीम के एक व्यक्ति को भी दे रहा हूँ।",
  "ta": "நீங்கள் இவ்வளவு கஷ்டத்தில் இருப்பது வருத்தமளிக்கிறது. நீங்கள் தனியாக இல்லை. தயவுசெய்து இப்போதே டெலி-மானஸ் 14416 எண்ணை அழையுங்கள். இது இலவசம், 24 மணி நேரமும் இயங்கும். உடனடி ஆபத்து இருந்தால் 112-ஐ அழையுங்கள். இந்த உரையாடலை எங்கள் குழுவில் ஒருவரிடமும் ஒப்படைக்கிறேன்."},
 "handoff": {
  "en": "I am passing this to our support team. They will reply here.", "hinglish": "Main ye hamari support team ko de raha hoon. Wo yahin reply karenge.",
  "hi": "मैं यह हमारी सपोर्ट टीम को दे रहा हूँ। वे यहीं जवाब देंगे।", "ta": "இதை எங்கள் உதவிக் குழுவிடம் ஒப்படைக்கிறேன். அவர்கள் இங்கேயே பதில் அளிப்பார்கள்."},
 "saving": {
  "en": "Our system is slow right now. Your request is saved and we will confirm it here.",
  "hinglish": "Hamara system abhi slow hai. Aapki request save hai, hum yahin confirm karenge.",
  "hi": "हमारा सिस्टम अभी धीमा है। आपका अनुरोध सेव है, हम यहीं पुष्टि करेंगे।",
  "ta": "எங்கள் சிஸ்டம் இப்போது மெதுவாக உள்ளது. உங்கள் கோரிக்கை சேமிக்கப்பட்டது, இங்கேயே உறுதி செய்வோம்."},
 "welcome": {
  "en": "You're welcome!", "hinglish": "Shukriya!", "hi": "धन्यवाद!", "ta": "நன்றி!"},
 "reminder": {
  "en": "A quick reminder about your {brand} order: we need your reply to deliver it.",
  "hinglish": "Aapke {brand} order ke liye ek reminder: deliver karne ke liye aapka reply chahiye.",
  "hi": "आपके {brand} ऑर्डर के लिए एक रिमाइंडर: डिलीवर करने के लिए आपका जवाब चाहिए।",
  "ta": "உங்கள் {brand} ஆர்டர் பற்றிய நினைவூட்டல்: டெலிவரி செய்ய உங்கள் பதில் தேவை."},
 "hello_friendly": {"en": "Hi {name},", "hinglish": "Hi {name},", "hi": "नमस्ते {name},", "ta": "வணக்கம் {name},"},
 "hello_formal": {"en": "Dear {name},", "hinglish": "Namaste {name} ji,", "hi": "नमस्ते {name} जी,", "ta": "மதிப்பிற்குரிய {name},"},
 "landmark_hint": {
  "en": "You can also send a nearby landmark.", "hinglish": "Aap paas ka landmark bhi bhej sakte hain.",
  "hi": "आप पास का लैंडमार्क भी भेज सकते हैं।", "ta": "அருகிலுள்ள அடையாள இடத்தையும் அனுப்பலாம்."},
 "button_yes": {"en": "Yes, correct", "hinglish": "Haan, sahi hai", "hi": "हाँ, सही है", "ta": "ஆம், சரி"},
 "button_change": {"en": "No, change it", "hinglish": "Nahi, badalna hai", "hi": "नहीं, बदलना है", "ta": "இல்லை, மாற்ற வேண்டும்"},
 "button_deliver": {"en": "Deliver it again", "hinglish": "Dobara bhej do", "hi": "दोबारा भेज दीजिए", "ta": "மீண்டும் அனுப்புங்கள்"},
 "button_return": {"en": "Return it", "hinglish": "Wapas le jao", "hi": "वापस ले जाइए", "ta": "திருப்பி அனுப்புங்கள்"},
 "button_online": {"en": "Pay online", "hinglish": "Online pay karunga", "hi": "ऑनलाइन भुगतान करूँगा", "ta": "ஆன்லைனில் செலுத்துகிறேன்"},
 "button_cash": {"en": "No, I will pay cash", "hinglish": "Nahi, cash dunga", "hi": "नहीं, नकद दूँगा", "ta": "இல்லை, பணமாகத் தருகிறேன்"},
}

SLOTS = {
 "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
 "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
 "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
 "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}
_EN_DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
_EN_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DAYS = {"en": _EN_DAYS, "hinglish": _EN_DAYS,
        "hi": "सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split(),
        "ta": "திங்கள் செவ்வாய் புதன் வியாழன் வெள்ளி சனி ஞாயிறு".split()}
MONTHS = {"en": _EN_MONTHS, "hinglish": _EN_MONTHS,
          "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
          "ta": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split()}


def say(key: str, lang: str, **values) -> str:
    return T[key][lang].format(**values)


def day_name(d: date, lang: str) -> str:
    return f"{DAYS[lang][d.weekday()]} {d.day} {MONTHS[lang][d.month - 1]}"
